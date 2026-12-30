---
status: fail
canonical: false
issue: "#550"
date: 2026-12-31
---

# #550 Round 1 独立审核

**Round 1 审核不通过。** 两个账号的短样片和两种渲染器的独立 CLI 切换均获实证。1024 两条样片把真实读数标到错误切点，生产 M5 的引擎与合成器解耦未完成，Windows CI 失败。下一轮是 Round 2。修复下列阻断项后，才用新候选做选型。

审核对象是 Draft PR #559 的 `feat/550-round2-material` @ `35ee7794ec687a2af82d8f9dc604c3865d59b6a0`。工作树与 PR 的最新轮次报告均为 Round 1。对照了实验设计、Round 1 原报告、未来智能交接及 `git show a96e0d5a:research/animation/2026-12-30-video-material-mechanism-audit.md`。未发现更早的 `audit-roundN`。两条审核轴由同一审核者直接核验。 [实验设计](2026-12-31-decoupling-experiment-plan.md) · [Round 1 原报告](2026-12-31-round1-decoupling-engine-report.md) · [未来智能交接](2026-12-31-fi-engine-handoff.md) · [Draft PR #559](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/559)

## Spec · 实验与成片

| 核验项 | 判定 | 独立证据 |
|---|---|---|
| H1 基准身份 | NOT_RUN | 两条历史定时交付候选的 SHA 前缀复核为未来智能 `5adaf10b`、1024 `6fe98781`。未找到创始人将其中任一 SHA 指认成基准的记录。v4.2 和 v5 仅供临时对照。 |
| 调研先于测试 | PARTIAL | 本机 `.scratch/spikes/round1-research/engines-*.md` 的最后修改时间为 01:35:43–01:35:52，四片交付 `manifest.json` 写于 01:54:42。已有按厂商、社区、实测分类的笔记，时间顺序与报告一致，文件时间无法证明每次访问先于首次 probe。Pillow+FFmpeg 笔记明确记载未核实平台创作者案例，许多社区条目仅核到搜索摘录。审核重开了 HyperFrames 官方仓库、Pillow 版本文档及 FFmpeg 格式文档，抽查的中文实践链接 `cnbugs.com/?p=8651` 本次未能打开。 [HyperFrames](https://github.com/heygen-com/hyperframes) · [Pillow 稳定版文档](https://pillow.readthedocs.io/en/stable/) · [FFmpeg 格式文档](https://ffmpeg.org/ffmpeg-formats.html) |
| 跨引擎控制变量 | PARTIAL | 两份 `shot-spec-*-8s.json` 各自产出两个版本。各对的解码 PCM 逐字节相同，字幕文本与 8 秒内的源 SRT cue 一致，末条各截在 8.000 s。题材、画幅和预设色板固定，两份 spec 的 `assets` 都为空。实际字号、字重、条形标签、进度轨及动画时间函数都随 adapter 一起变化。 |
| H2 主因归属、H4 连续画布 | PARTIAL | 四片都像静态结果卡。HF 两片在 0.5 s 已有条形，1.0–1.2 s 已接近定长，约 2 s 两行读数齐。Pillow 两片到约 4 s 仍缓慢填条。两种实现都未显示对象的实际状态迁移。静止统计一致复测，现有组合无法估计引擎、模板、动画设计与素材各自的影响。 |
| H6 两账号覆盖、优胜选择 | PARTIAL | 未来智能与 1024 各有两条 8 秒代表段。Round 1 的代表段覆盖通过。双账号各至少一条 ≥45 s 的完整候选、账号级优胜及其他引擎的实渲均为 `NOT_RUN`。原报告 §5 区分了可导出与观感，§8 的 HyperFrames「唯一在 2 个账号上跑通」与同页 Pillow 结果冲突。 |
| 360px 静音画面与参考 | PASS | 审核从原 MP4 重新抽取 360px 宽图片，短片逐秒检查并加查切点及字幕间隙。抖音库仅查本地两条指定样本，按下表时间码复核。 |
| 360px 带声连续观感 | NOT_RUN | 当前审核会话无法接收听觉输入。已解码四条的 AAC、复算 PCM/LUFS 并与画面 cue 对照，能证明每对使用相同声轨，也能定位暂停及句尾截断风险。「听起来同步」、音色、断句、参考片的声画节奏仍待实际播放复核。 |
| 1024 证据与画面标签 | FAIL | 两片的 `04.20s / 15.59 / 0.00` 错配。原始 A/B 复算及缺失的证据路径见下文。 |

### 实际媒体与 360px 核验

四条 `2026-12-31/550-round1-head2head/` 成片均为 **8.000 s、240 帧、1080×1920、30/1 fps、H.264/yuv420p、BT.709 原色/传递/矩阵、tv 限幅、1 条 AAC 48 kHz 单声道**。文件整段解码成功，完整 SHA-256 与交付清单相符。诊断统计用 `ffmpeg -vf fps=5,scale=90:160,format=gray`，横屏参考改为 `90:50`。帧间 8-bit MAD ≥0.35 记活跃，≥10 计大变化，均只用于辅助定位。

```text
ffprobe -v error -count_frames -show_streams -show_format -of json <sample.mp4>
ffmpeg -v error -xerror -nostdin -i <sample.mp4> -map 0:v:0 -map 0:a:0 -f null -
ffmpeg -v error -i <sample.mp4> -an -vf fps=1,scale=360:-2 <scratch/frame-%03d.png>
ffmpeg -v error -i <sample.mp4> -vn -c:a pcm_s16le -f hash -hash sha256 -
```

解码 PCM SHA 前缀为未来智能每版 `ecf925b30bcb22a0`、1024 每版 `e4d81de1bf561a9d`。1024 两版在约 3.23–3.53 s 均有低电平间隙，接近画面字幕空档。音轨与字幕 cue 都在 8.000 s 截止，原 SRT 末句在未来智能延至 9.215 s、1024 延至 10.813 s。

| 实看文件 | SHA-256 前缀 | 活跃比较 | 最长近静止 | 旁白 LUFS-I |
|---|---|---:|---|---:|
| 未来智能 · Pillow+FFmpeg | `99ca4630f88ceafd` | 2/39（5.1%） | 4.6 s（3.2–7.8） | −19.4 |
| 未来智能 · HyperFrames | `661c1187556c48b8` | 8/39（20.5%） | 2.4 s（0.6–3.0） | −19.4 |
| 1024 · Pillow+FFmpeg | `10a8eb4186d3a7b9` | 3/39（7.7%） | 3.2 s（0–3.2） | −21.3 |
| 1024 · HyperFrames | `b4165afd1f9b8a03` | 6/39（15.4%） | 3.2 s（3.6–6.8） | −21.3 |

| Round 1 原报告中的观察 | 判定 | 原画复核 |
|---|---|---|
| 未来智能 Pillow 0–3 s「整屏无变化」、3–7.8 s 条形慢长 | PARTIAL | 0/1/2/3 s 条形已连续增长，3–4 s 后趋平。3.2 s 与 7.6 s 空字幕，3.5/5.1/7.9 s 切换 cue，标题、面板和大片留白长期固定。条端文字细小。 |
| 未来智能 HyperFrames 0–1 s 两行入场、1–3 s 条形生长、3–7.8 s 只剩游标与字幕 | PARTIAL | 0.5 s 首条形已显著展开，1.0 s 第一行可见、1.2 s 第二行尚不清晰、2.0 s 两行可见。1–3 s 条形主体已定长且全程缺标签，3 s 后画面主状态停住。两版中部大片闲置，观众看不见 02 到达与接手。 |
| 1024 两版 0–3.2 s、3.5–6.9 s、7.1–8 s | PARTIAL | Pillow 0.5/1.5/2.5/3.2 s 条仍在长，HF 第一秒已出条、两行约 2 s 齐。3.3 和 6.9 s 两版均空字幕，3.5/7.1 s 开始进入下一条。3.5–6.9 s 字幕要求找黄色 02，四周和卡片中均无该对象。Pillow 的零值条近乎不可见，HF 将 0 画成约 8 原始像素的条且缺标签。 |
| v4.2 约 2 s 进等待区、9.6–9.9 s 第一次交接、12 s 复位、16 s 第二次交接 | PARTIAL | 1 s 空队列，1.8 s 已见 02。9.6→9.9 s 交接属实。12.0 s 仍为旧结果，13.0 s 已复位。15.0 s 未交接，15.8 s 已完成第二次交接。 |
| v4.2 17.0→17.2 s 复算图、21 s 到达线、24–29 s 仅字幕 | PARTIAL | 17.13 s 仍是队列，约 17.17–17.20 s 已换图，21 s 同到达线。24/25/26/27/28/29 s 主标题固定，副标题、到达线高亮、等待条强调和结尾文字均在变。29–30 s 有结论与范围，未见独立片尾行动提示。 |
| 1024 v5 15.0/34.8 s 大变化、29.8–34.2 s 近静止 | PASS | 14.9→15.0 s 从 A/B 切换到采样框。34.2 s 仍是读数边界，34.7 s 已回 A/B，34.8 s 为 5fps MAD 命中时点。29.8–34.2 s 卡片几乎停住，仍有帧号及源时码细小变化。 |
| AI趋势报 `7647863360217713946` | PARTIAL | 0–4 s 反例与花字、12–23 s 页面与局部、约 24 s 落地页、45–57 s UI 演示基本属实。透视页在 5 s 画面清楚，双页实际在约 7–8 s、10–11 s 间出现。第二仓库 33 s 已出现，34 s 仍在第二仓库。57 s 仍是界面，58–64 s 为第三方影视片段，65 s 转片尾。 |
| 小白debug `7698986937880743211` | PARTIAL | 9–13 s 展示可辨的 `transformers` 代码表达，47–54 s 展示 `vllm serve` 与 API 示意，画面不足以证实实时录制。14–19 s 手机/服务端发出、回包、打勾，20–23 s 队列增量与时钟，24–27 s 排除加 GPU，28–39 s 插入中间层均可定位。组件于 62–63 s 入画并标全，59–61 s 仍在铺题。 |

其他媒体的 `ffprobe` 实测均带一条 AAC，并为 30/1 fps。未来智能 v4.2 为 `d30ff809`、30.400 s/912 帧/1080×1920、AAC 48 kHz 单声道、活跃 42/151、近静止 1.6 s。1024 v5 为 `d67be034`、42.633 s/1279 帧/1080×1920、AAC 48 kHz 单声道、活跃 73/212、近静止 4.4 s。AI趋势报为 `04244005`、67.245 s/2017 帧，活跃 248/335、近静止 2.2 s、48 次大变化。小白debug 为 `b83f1c3e`、787.735 s/容器 23632 帧，前 90 s 活跃 293/449、平均 MAD 5.43（原报告 5.42）、近静止 1.8 s。两条抖音参考为 1920×1080、AAC 44.1 kHz 双声道，比较仅取镜头表达。

账号 DNA 要求与观察相符。未来智能要保留可追踪的工程对象和证据状态，小白debug 的 14–23 s 展示了如何把对象状态变化落在同一画布上。未来智能两个引擎的卡片都没有队列对象。1024 要优先展示来源画面、固定观察窗与读数对应的前后帧，AI趋势报的 12–23 s 展示原页接局部的做法。1024 两片只有合成卡片，真实录屏覆盖 0%，与正式候选的 70% 真实来源要求有差距。两账号静止上限分别为 2.0 s / 2.5 s，四条均超出。两账号 DNA 的原始字幕边距 120px 在 1920px 高画布占 6.25%，样片统一用 10%（192px），可当实验留白，尚不能算 DNA 字号和完整安全区约束在两引擎实现等价。 [未来智能 DNA](../../config/accounts/x-superplay-future-intelligence.json) · [1024 DNA](../../config/accounts/x-superplay-1024.json)

### 1024 错配复算

用 `scripts/video_boundary_compare.py` 在 `<OUTPUT_ROOT>/2026-12-30/550-fifo-review/01.mp4`、`02.mp4` 上比较相邻帧。两条 1024 样片的 `shot-spec-1024-8s.json` 指向仓内不存在的 `projects/e2e-1024-edit-evidence/sources/measurement.json`。现有 `frame-pixel-measurement.json` 采用第二种裁切，v5 视频在成片 15.0 s 显示其 4.20 s 对应读数。

| 裁切与采样 | 4.20 s / f126 | 8.33 s / f250 | 12.60 s / f378 |
|---|---:|---:|---:|
| `--crop 84 370 912 776 --sample 228 194` | 13.2412 / 5.0775 | 19.0860 / 4.8948 | **15.5907 / 0.0000** |
| `--crop 72 365 930 785 --sample 228 194` | **12.9646 / 4.9288** | 18.7637 / 4.7527 | 15.5141 / 0.0000 |

当前卡片将第一种口径的第 378 帧数值挂在第 126 帧上。实测数源可追溯，错误在时码绑定。未来智能 `replay.json` 有等待 3/5 s，另有接手 4/6 s。两片 4/5 s 的条形缺一致的衡量对象，Pillow 只显示单位、HF 连标签也没有，读者无法区分等待和接手。 [1024 证据回执](../../projects/e2e-1024-edit-evidence/sources/frame-pixel-measurement.json) · [未来智能复算](../../projects/e2e-fi-fifo-evidence/sources/replay.json)

## Standards · 入口契约、测试与治理

| 核验项 | 判定 | 独立证据 |
|---|---|---|
| 账号 DNA 不选择或否决引擎 | PASS | 两份视频 DNA 已移除 `motion_profile.backend`。`motion_backend.resolve_motion_backend` 从 `none`、项目配置、intent 或 `unset` 得出决定，旧 DNA 只记录。已执行 `tests/test_m5_motion_integration.py` 对应的旧 DNA、显式选择及 `none` 断言。 |
| H3 同 spec 的 CLI 切换 | PASS | 在隔离临时目录，用同一 `shot-spec-fi-8s.json`（SHA 前缀 `2ac64591d25470fa`）运行 `python scripts/engine_render.py --engine <name> --spec <same-file> --out-dir <scratch> --json`。Pillow 12.3.0 和 HyperFrames 0.10.75 都返回 `EXECUTED`、240 帧/8000 ms，输出 SHA 前缀分别 `9a7c2e60` / `6fef9a4e`。这是静音镜头渲染复验。 |
| 注册即能执行、消除执行白名单 | FAIL | 内存登记 `audit-registered-fixture` 后 `is_registered=True`、缓存 `MOTION_CHOICES` 中缺失，`render_engine` 返回 `ENGINE_RENDER_UNSUPPORTED`。`scripts/engine_render.py:163` 的 `_RENDERERS` 实际只有两项，外部 `entry` 只用于 probe。`animation_backend.py:33` 的真实 clip 分派仍是固定三项，`m5_motion_stage.py:643` 的重渲白名单仍固定，`motion_planner.py:728` 无参数时仍默认 Huashu Art Motion。 |
| M5 消费渲染输出和切换合成器 | FAIL | `m5_motion_stage.py:686` 把验证过的项目相对 spec 原样交给以仓根为 cwd 的子进程。`engine_render.py:195–200` 写文件和回执，未登记 M5 generated asset；`m5_storyboard_stage.py:280` 要求该资产已登记。`m5_pipeline.py:480–483,604–607` 固定调用 Easel 及其 probe。独立 CLI 的 `--compose` 固定 FFmpeg，组合回执 `engine_version=null`；交付包只附成片合成回执，版本字段亦为空。生产入口端到端为 `NOT_RUN`。 |
| H5 缺依赖早失败 | PARTIAL | 清除 `CONTENTOPS_HYPERFRAMES_CLI` 的子进程运行返回 2 / `BLOCKED / RUNTIME_MISSING`，`receipt=null`。`resolve_easel.py --offline` 返回 1 / `BLOCKED / no Easel runtime found`。M5 未证实在高成本步骤前探测所选的新 shot 引擎。 |
| H7 视觉约束与引擎拆开 | PARTIAL | 同一 spec 的调色及部分布局参数生效，仍缺完整的字号、安全区和证据输入兑现。`shot_engine.py:246–255,396–405` 两种布局均从 `left_pct` 推导左右对称边距，独立 `right_pct` 没有应用。 |
| 测试更新及 CI | PARTIAL | `b197c694` 更新 `test_m5_motion_integration.py`，新增 `test_engine_registry.py`，CI manifest 已接入。审核本机重跑 registry 9、M5 112、production gates 72、visual QC 31，通过。覆盖仍缺外部 adapter 实际调度及 M5 从相对 spec 到资产登记、storyboard 和成片的回归。受审 SHA 的 Ubuntu 与 repo policy 通过，Windows `test_visual_qc_states.py::test_rejects_incomparable_samples_and_drift` 报 `ValueError not raised`，同用例本机通过，CI 仍失败。 [Windows 失败日志](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/52808273854/job/163463130695) |
| 分支、PR、main | PASS | `git ls-remote` 返回 PR 头 `35ee7794` 和 `main` `f229bd4b`。`git merge-base --is-ancestor b197c694 origin/main` 返回 1。PR 开放且为 Draft，目标为 `Xander-Xai/repo-delivery-readiness-audit`、标题和正文引用 #550，分支已登记至 2027-01-13。 |
| 人审、发布、付费 provider | PASS（回执与所见执行范围） | 四条成片回执均 `human_review=NOT_RUN`、`production_ready=false`、`publish_authorized=false`、`execution_authorized=false`。复查脚本调用既有本地旁白和本地 renderer/FFmpeg。审核只做本地诊断渲染、测量及测试。历史全机网络或账单记录 `NOT_RUN`。 |
| 证据与指标真实性 | FAIL（证据呈现） | 视频文件哈希、活跃度和近静止区间可独立重现。1024 切点归属与证据路径错误会让读者得出错误对照。未发现业务或发布指标被写入对拍结论。 |

## 必须修（阻断下一轮）

以下为 Round 2 的入场修正与出轮验收项。

1. **先修证据再渲。** 修正 `550-round1-head2head/render-head2head.py` 与 `shot-spec-1024-8s.json` 的时间码、裁切口径、可解析 `evidence_refs`。把源帧号、两份源 SHA、裁切、采样尺度、测量结果写入同一回执，由自动校验阻断错绑。未来智能 spec 用同一到达点与 **等待 3/5 s** 驱动画面，接手时间单独标注。
2. **证明正常入口能换且能消费。** 在 `m5_motion_stage.py` 统一项目相对 spec 的校验和传参，让 shot adapter 走现有 `media/generated_clip.py` 登记与项目侧回执。把注册、执行能力及 preflight 对齐，在 `production_gates.py`、`engine_render.py`、`animation_backend.py` 补同契约的实际调度和缺依赖早失败。扩展测试到同一项目正常入口从 spec 到 storyboard 的两引擎跑通。实验合成器在 `engine_render.py` 提供显式选择和统一回执，生产 Easel 的采用决定交 ADR-023。
3. **清除 Windows CI 红灯，隔离现有 QC 改动。** 在 `tests/test_visual_qc_states.py` 先确认漂移 fixture 的改写回调确实触发，排查 `scripts/video_boundary_compare.py` 传入的 resolved path 与 fixture 比较的原路径在 CI 上是否不同。保留对字节漂移的拒绝断言，复跑 Windows CI。工作树已有 `config/media/video-eval-rubric.json`、`src/contentops/media/video_eval.py` 的 E10 回退差异，未纳入受审提交。下一轮候选的 QC 须绑定已提交的阈值版本与样片哈希，清楚记录处理该既有差异的决定。
4. **重做能解释差异的对拍。** 在 Round 2 报告中先登记两引擎的官方版本链接和已打开的创作者案例、访问日期及可复用作法。锁定旁白 PCM、字幕文本/时码、字号、帧率、画幅、资产哈希、对象事件与合成条件，分别做同分镜跨引擎和同引擎模板消融。带声播放做逐秒盲评，记录听觉、字幕与画面的问题。交付从 shot spec、素材、原渲染回执到合成输出 SHA 可互相追溯的清单。
5. **双账号各交一条完整候选。** 未来智能展示连续对象与可核工程输入、命令或输出；1024 采用授权录屏，同屏或同窗 A/B，并显示证据采样帧和准确读数。项目侧收齐 `script/capture-plan.json`、`sources/assets.json`、claim 关联及 QC 回执。每账号至少一条 ≥45 s 完整候选，并附第二引擎同段对拍。正式脚本、配音与发行继续遵循各自门禁。

## 建议修

- 在 Round 2 报告及 PR 摘要里更正「唯一跑通」、24–29 s「只有字幕变化」及抖音参考边界。明确源时码、输出时码和 5fps 检出时点。
- 在 `shot_engine.py` 将字形、字号、四侧安全区及条形标签写进共同视觉契约。对零值选择明确的 0 标识，并让 360px 最密画面通过可读性检查。
- 在交付清单同时保存纯画面与合成后的 SHA，明确 renderer、compositor、版本、规范化 spec 哈希、素材/脚本输入哈希及渲染日志，避免用文件名补空缺版本。

## 保持待定

- H2、H4、H6 的因果结论、账号引擎优胜、主链与模板退役决定，等可比完整候选与 360px 盲评。
- 其他候选引擎实渲、HyperFrames 0.10.75 与生产导入锁 0.8.222 的兼容、平台真机安全区及具名人审，均 `NOT_RUN`。

## 待创始人拍板

1. 指认认可的「定时 Codex 成片」文件、SHA 或能绑定文件的出处。当前沿用 v4.2 / v5 的临时对照口径。
2. 确认双账号工程题材、录屏与终端的可展示范围、可使用旁白及权利。
3. 确定是否授权隔离环境补装冻结 Easel 或锁定的其他候选运行时，以及是否扩大到整片合成实验。生产切换另按 ADR-023 具名决策。 [ADR-023](../../docs/adr/ADR-023-compositor-policy.md)

关闭本次审计时，#550 整体保持开放，PR #559 保持 Draft。下一项是 Round 2 修复证据绑定并复验生产入口。审计抽帧及复验文件保留在临时任务目录，待复核使用，未执行清理。开始审计前已存在的两处 E10 工作树差异与既有 stash 留作原有工作处理。
