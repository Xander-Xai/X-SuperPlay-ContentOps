---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 3 · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 3（最终轮）：引擎决策、完整链路与双账号最终成片（2026-12-31）

> 口径：按 [解耦实验设计](2026-12-31-decoupling-experiment-plan.md)、[Audit 1](2026-12-31-audit-round1.md)、[Audit 2](2026-12-31-audit-round2.md) 执行。本文件里的「实测」都是 2026-12-31 在本 worktree `feat/550-round2-material` 跑出来的；没跑的写 `NOT_RUN`。所有成片是**内部实验样本**：`production_ready: false`、`publish_authorized: false`、`human_review: NOT_RUN`，不是发布件。成片、回执、spec、联系表在 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/`（清单 `550-round3-manifest.json`、`550-round3-acceptance.json`）；过程文件在 `.scratch/spikes/round3/`（gitignored）。

## 0. 结论摘要

1. **Audit 2 的三条阻断已修并有回归测试**：① 1024 冻结帧按**精确源帧号**解码（`select=eq(n,frame)`，不再用毫秒 `-ss` 四舍五入），屏显标签与读数表由已验证的 `frame-pixel-measurement.json` 推导，交换 A/B、改数值、错帧、错裁切、错标签都会在渲染前 `EVIDENCE_MISMATCH`；② 同一项目、同一份 spec、同一 `placement/asset_id` 依次用 `pillow-ffmpeg` → `hyperframes 0.10.75` → `remotion-film 4.0.551` 跑通 `stage_motion → 登记 → stage_assets → stage_storyboard`，旧引擎 manifest 行被移除，失败可回滚；③ HyperFrames 播放窗边框改为独立定时层、Remotion 边框改为 Sequence 内覆盖层、三者按同一帧边界与同一字重渲染，预检在缺 GSAP/字体时直接拒绝。本机带运行时 `tests/test_engine_registry.py` **17/17**（含三引擎切换）；无运行时的干净环境走 SKIP 分支。
2. **双账号节拍重排后 `static_hold_limit` 由 FAIL 变 PASS**：未来智能 51.567 s / 1547 帧 / 36 句；1024 46.067 s / 1382 帧 / 31 句。5 fps 90×160 灰度 MAD 最长近静止：未来智能 **1.0 s**（上限 2.0 s），1024 **1.4 s**（上限 2.5 s）。逐句状态线（FI）、模型时钟（FI）、按句切分并改标签的播放窗（1024）和只取源片有运动的片段（1024）共同撑住节拍；这是分镜/节拍的改动，不是引擎改动。
3. **三引擎同 spec 对拍完成（两账号共 6 条最终成片）**：`pillow-ffmpeg`（Pillow 12.3.0 + FFmpeg 8.1.1）、`hyperframes`（0.10.75）、`remotion-film`（4.0.551）用同一份 spec、同一旁白 WAV/SRT、同一证据绑定输出；三条合成分辨率 1080×1920、30 fps、H.264/yuv420p、BT.709 三元组 + tv、AAC 48 kHz 单声道。数字见 §4。**终审版（2027-01-01 补记，见 §9）**：两账号终审成片改为 Round 15 安全区版式 + 本轮响度归一（−14.6~−14.8 LUFS），`video_eval` 两条均 PASS；文件/哈希见 §9.2。
4. **最终引擎决策（建议，待用户按 ADR-023 拍板）**：**主链 = HyperFrames shot-spec 渲染**；**Pillow+FFmpeg 为同 spec 的等价渲染/独立验证与离线回退**；Remotion 专项留用；Manim / Huashu 两套 / Easel v0.3.0 暂停待补测；Motion Canvas 与 Easel v0.2.1 建议退役；旧「单镜短片 + 硬切拼接」模板与整屏替换转场退役。完整表见 §3。
5. **基准身份仍缺失证据（H1）**：未找到用户认可的「定时 Codex 成片」文件/SHA。v4.2（`d30ff809…`，30.40 s）与 1024 v5-evidence（`d67be034…`，42.63 s）继续作为**临时对照，非基准**；抖音两条参考只做画面拆解。见 §2。
6. **仍待具名人审/拍板**：带声主观盲评与具名 human review `NOT_RUN`；1024 真实授权录屏仍缺（本轮成片在画面与字幕里明确写「自制对照 / 不是线上录屏」）；同引擎模板消融与「连续 vs 拼接」正式对照 `NOT_RUN`；Easel/Manim/Motion Canvas/Huashu 实渲 `NOT_RUN`；生产合成器切换（ADR-023）未批准。

## 1. 两轮审计意见处理（已修 / 不修并说明 / 待用户拍板）

### 1.1 Audit 2「必须修」逐条

| # | Audit 2 要求 | 处置 | 本轮证据 |
|---|---|---|---|
| 必 1 | 修 1024 证据帧并绑定屏显：源帧号、A/B 资产、裁切、采样；屏显标签与表行从已验证记录生成；`MediaSource` 按精确帧号解码；回执同绑源 SHA、实际帧号/PTS、冻结图 SHA 和数值；补 f125/126、f249/250、f377/378 像素回归，覆盖交换 A/B、改数值、错帧、错裁切 | **已修** | `shot_engine.py`：`media` 段规范化新增 `source_frame / source_start_frame / source_fps / from_frame / to_frame / pts_ms`（冻结帧必须有帧号或 `source_start_ms`，否则 `SHOT_SPEC_INVALID`）；`validate_evidence()` 现在把测量记录的 `first_sha256/second_sha256` 与 spec 的 `first_asset/second_asset` 资产逐一交叉绑定，校验 `crop_xywh`、`sample_wh`、逐帧读数（5e-4）、每个冻结段的帧号必须是声明边界的切前 N-1 或切后 N、裁切必须等于记录裁切、`badge` 必须等于从记录与资产标签生成的字符串、`data.rows` 必须等于生成的表行；返回 `display{rows,badges}` 与 `media[]` 绑定。`engine_render.py`：`MediaSource` 冻结帧用 `-vf select=eq(n\,FRAME),crop…,scale…` 按帧号解码（播放窗用 `select=between(n,start,start+n-1)`），记录 `decoded_rgb_sha256`、`decoded_png_sha256`（HF/Remotion 落盘 PNG）、`source_frame`、`pts_ms`、`asset_sha256`、`reading`；`render_engine()` 在渲染后把实际解码逐字段对齐绑定，不一致 `EVIDENCE_MISMATCH`；回执 `evidence.media[]` 同绑这些字段。测试：`test_frozen_frames_decode_by_exact_frame_number_and_bind_the_receipt`（6 帧 × A/B 与独立 ffmpeg 精确帧解码哈希一致、pre/post 不同、PTS 正确）、`test_evidence_binding_refuses_swapped_values_frames_and_crops`（交换 A/B（含路径与 SHA 同时换）、只换 SHA、改屏显表行、改测量读数、错帧 124、错裁切、错 badge 全部拒绝） |
| 必 2 | 贯通同项目切换：`generated_clip.py`/`engine_render.py`/`m5_motion_stage.py` 定义安全替换与失败回滚；注册表同时描述可执行入口与依赖；`production_gates.py` 渲染前拒绝缺适配器或 GSAP；同一项目同一字节 spec 依次跑至少两引擎到 storyboard | **已修** | `generated_clip.py`：同一 `asset_id` 在 `assets/generated/` 下由不同 shot-spec 引擎重渲时按「同一生成占位替换」处理（更新 `sources/assets.json`、`script/assets.json`，并从旧引擎 `work/m45/<old>-media-manifest.json` 删除该 asset 行）；非生成的真实源资产仍 `ASSET_ID_COLLISION`。`engine_render.py`：项目登记（sidecar、`receipts/<engine>-<asset>.json`、新输出）包在 `restore_clip_files_on_error` 中，快照 `sources/assets.json`、`script/assets.json`、所有 `work/m45/*-media-manifest.json`；失败整体回滚；项目 receipt 补 `output.path / output_sha256 / placement_id / asset_id` 供强制重渲校验。`engine_registry.py`：内置 shot-spec 引擎带 `metadata.adapter`；`config/engines/*.json` 可声明 `adapter`/`probe_key`；`render_engine()` 按 adapter 派发（外部声明名字也能执行）；`_probe_external` 委托 adapter 探测并检查 `entry`；hyperframes 探测现在要求 CLI + node + `CONTENTOPS_GSAP_FILE` + 字体现存（缺 GSAP → `available:false`，`production_gates.runtime_readiness` 渲染前报 `hyperframes engine runtime is unavailable: … CONTENTOPS_GSAP_FILE`）；`remotion-film` 同。`m5_motion_stage.py`：强制重渲白名单允许任意注册 shot-spec 引擎，`forced_render_paths` 支持 `<engine>` 目录，`forced_render_digest` 兼容 engine receipt 字典。`motion_planner.build_auto_plan` 无 `backend` 不再默认 `huashu-art-motion`（报 `AUTO_MOTION_BACKEND_UNSET`）。测试：`test_same_project_engine_switch_replaces_pointer_and_rolls_back`（本机带运行时：`pillow-ffmpeg` → `hyperframes` → `remotion-film` 同一项目同一 spec 同一 `L1/motion-a` 依次到 storyboard，旧 manifest 无残留，失败回滚恢复指针）、`test_declared_engine_executes_through_its_adapter`、`test_probe_and_preflight_refuse_hyperframes_without_gsap` |
| 必 3 | 消除适配器画面差异后再重做受控对拍：修 HF 播放窗容器显隐与 Remotion 边框；固定字号字重；回归 17.900 / 24 / 35 / 42.100 / 46.800 边界帧；记录官方版本、已打开创作者实例与调研先后；再做同分镜跨引擎、同引擎版式/节拍消融、连续/拼接对照、随机顺序 360px 静音及带声盲评 | **部分：适配器差异与跨引擎对拍已修已做；同引擎模板消融、连续/拼接正式对照、带声盲评 NOT_RUN** | `shot_engine.py`：HF 播放窗的 4px 边框改为独立 `class="clip" data-start/data-duration` 定时层（外容器不再带边框，窗外不留空框）；HF `<video data-media-start>` 与 Remotion `trimBefore` 用 `source_frame/source_fps` 的 PTS；HF/Remotion/Pillow 的窗口起始/结束统一用 `from_frame/to_frame`（fps 量化）；Pillow `_pillow_font(size, weight)` 用 `set_variation_by_axes` 渲染与 HTML 相同的字重（kicker 650 / headline 760 / caption 730 / chip 800 / row value 700 / 其余 400），并用同一字号。测试：f125/126 等像素回归（必 1）；最终成片（§4）三引擎同 spec。**未做**：同引擎模板消融、连续画布 vs Easel 拼接的正式对照、随机顺序 360px 静音/带声盲评与具名回执（→ 待具名人审） |
| 必 4 | 重排双账号候选节拍并复跑 QC：FI 优先 03.0–09.4 / 37.0–40.2 s；拆开案例编号与请求编号；1024 优先 35.0–38.2 s；预告/动作/放大窗对齐、压掉轮空间隙；用 2.0/2.5 s 门槛复跑 `video_eval`，摘要绑定最终 SHA 与 rubric | **已修** | 见 §4：FI 51.567 s（36 句，句间 0.14 s，每句一条状态线 + 模型时钟 1.2 s/格 + 6 轮对象推进；面板行改为「实验 A/B · 一号 4s/6s」与请求号 01/02 分开）；1024 46.067 s（31 句，冻结 12 步从第 7 句起、播放窗只取源片实测有运动的 0.5–8.49 s / 4–8 s / 12.6–15.7 s 片段，按句切分并改 badge，媒体段合并后对全片帧连续覆盖无空隙）。`video_eval`（rubric 1.0.0，已提交阈值）最终成片 `static_hold_limit` PASS（最长 1.0 / 1.4 s），其余见 §4.3 |
| 必 5 | 让 1024 的最终候选具备真实来源：接入授权录屏、capture-plan、claim 关联、qc_video 回执；未获批时诊断动画保留为内部对照 | **未修（待用户拍板）** | 本机没有经创始人授权的真实操作录屏。1024 最终片仍用项目自有诊断动画（`source-a-cut.mp4` / `source-b-flow.mp4`，SHA 与测量记录绑定），画面与字幕明确写「自制对照」「不是线上录屏」；正式项目的 `script/capture-plan.json`、claim 关联与 `qc_video` 回执 `NOT_RUN` |

### 1.2 Audit 2「建议修」与「保持待定」

| 项 | 处置 |
|---|---|
| 修正 Round 2 的时间点/活跃度建议线/单账号渲染速度/Windows CI 状态；统一「源片时码/成片时码/5 fps 检出起点」；稳定复跑耗时才比较 | **已吸收**：本报告全部用「成片时码」（`video_eval` 输出的起点），不写源片时码；活跃度建议线按 rubric 的 30%（advisory），不再写 50%；CI 状态只写本轮推送后由 GitHub 复跑，不写「待跑」；渲染耗时只作单次实测记录，不据此排序 |
| 本地交付清单同时索引最终 MP4、纯画面、渲染回执、WAV/SRT、脚本输入；补 spec-only 哈希、rubric 哈希、完整命令索引 | **已修**：`550-round3-manifest.json` 每条成片带 `sha256`、`duration_s`、`frames`、`fps`、`resolution`、`size`、`codec/pix_fmt/color`、`audio`、`pure_picture{file,sha256,receipt}`、`spec_sha256`；`550-round3-acceptance.json` 每条带 `video_eval` verdict/checks、activity、loudness、解码 PCM 哈希与声明状态 |
| 360px 先验证最密一屏，放大读数及身份标记；FI 以工程状态作焦点；1024 把可辨源窗与读数相邻放置；DNA 导出字幕 47 px / 垂直 120 px / 两侧 7% | **已修（可见部分）**：字号整体上调（面板行 40–42 px、舞台标签/状态 40 px、badge 38 px、字幕 47 px）；调色板取 DNA `motion_profile.palette`（`accent2` 改用 DNA `ink` `#F1F5F9` 以保证灰阶对比）；安全区 `bottom_pct 6.25`（=120 px/1920）、`left/right 7%`、字幕 47 px。360px 抽帧目检见 §4.4。**未做**：由 `config/accounts/*.json` 自动导出 spec 的字段（本轮仍由构建脚本填写相同数值） |
| 保持待定：创始人基准、H2 因果归属、H4 生产连续/拼接、H6 账号最佳引擎、主链与退役决定；Easel 两版本、Manim、Motion Canvas、Huashu 系列实渲、HyperFrames 生产导入锁兼容、正式 M5 端到端、平台真机、具名人审 | **保持待定 / NOT_RUN**，见 §3、§5、§6 |

### 1.3 Audit 1 项（Round 2 已修，本轮复核）

- 解耦（DNA 不选引擎、`resolve_motion_backend` 优先级、`MOTION_CHOICES` 动态、`KNOWN_BACKENDS` 注册表化）：Round 1/2 已改，本轮未回退；`test_engine_registry.py` 前 5 项继续覆盖。
- 正常入口（`m5_motion_stage → engine_render → generated_clip → stage_assets → stage_storyboard`）：本轮继续通过（三引擎 45 帧项目 + 三引擎切换项目）。
- E10 既有阈值回退 patch 仍在 `.scratch/spikes/round2/preserved-e10-worktree-diff.patch`（未提交），本轮 `video_eval` 使用已提交的 `config/media/video-eval-rubric.json` 1.0.0。

### 1.4 不修并说明（本轮明确不做）

| 项 | 原因 |
|---|---|
| 带声主观盲评与具名 human review | 本会话没有听觉输入，也没有可署名的审片人；只做程序化核对（PCM 哈希、响度、字幕时码对齐）并如实标 `NOT_RUN` |
| 真实授权录屏（1024） | 未获用户授权（拍板项 2）；按「未获批时诊断动画保留为内部对照」处理 |
| 同引擎模板消融、连续 vs 拼接正式对照 | 没做：本轮把算力用在修复与最终成片；这两项是选型归因实验，不影响当前「引擎是渲染器、spec 是主时间轴」的结论；保留为 NOT_RUN |
| Easel / Manim / Motion Canvas / Huashu 实渲 | 运行时缺失或需手动授权；按设计「缺失写明 NOT_RUN 原因」，不降级冒充 |
| 生产合成器切换（Easel → 其它） | 属 ADR-023 的具名决策，本轮不代签；实验合成器只用 `engine_render --compose`（ffmpeg） |
| 平台真机安全区、封面、发布 | 不做；`production_ready=false`、`publish_authorized=false` |

## 2. 基准片与抖音参考的带时间戳拆解（只读分析）

### 2.1 身份与可信度

| 对象 | 身份 | 状态 |
|---|---|---|
| 用户认可的「定时 Codex 成片」 | **缺失证据**：找不到文件/SHA/出处把某条片标为认可基准（Round 1 只读搜索 `D:\AI-Outputs`、`D:\Temp\AI-Agents\codex`、orca workspaces、`schtasks`；本轮未新增证据） | `NOT_RUN / 缺失证据`（H1） |
| 未来智能 v4.2-evidence | `x-superplay-future-intelligence-fifo-v4.2-evidence-2026-12-30.mp4`，SHA-256 `d30ff8091c0e599d450daf5c166f01c756bbcba3f2282b403404092c429fdb67`，30.400 s / 912 帧 / 1080×1920 / 30 fps | **临时对照，非基准** |
| 1024 v5-evidence | `x-superplay-1024-edit-continuity-v5-evidence-2026-12-30.mp4`，SHA-256 `d67be0346264fee989ece452492d40fd6c7be1172a6cda81ffec3ee654c79418`，42.633 s / 1279 帧 | **临时对照，非基准** |
| 抖音参考 A（1024） | 「AI趋势报」`…GitHub神级项目一键复刻顶级UI…`（ID 7647863360217713946），SHA-256 `04244005…`，67.245 s，1920×1080 / 30 fps | 只读，不进成片 |
| 抖音参考 B（未来智能） | 「小白debug」`…大模型推理引擎vLLM 是什么…`（ID 7698986937880743211），SHA-256 `b83f1c3e…`，787.735 s（只分析前 90 s） | 只读，不进成片 |

### 2.2 量化读数（5 fps / 90×160 灰度 / MAD≥0.35 为活跃，Round 1 实测，本轮沿用）

| 对象 | 活跃帧 | 平均 MAD | 最长近静止 | 大跳切 | 响度 |
|---|---:|---:|---:|---:|---|
| 未来智能 v4.2（临时对照） | 27.8% (42/151) | 0.555 | 1.6 s（22.2–23.8） | 0 | −19.4 LUFS |
| 1024 v5-evidence | 34.4% (73/212) | 0.783 | 4.4 s（29.8–34.2） | 2 | −18.4 LUFS |
| AI趋势报（参考 A） | 74.0% (248/335) | 8.602 | 2.2 s（52.6–54.8） | 48 | −22.0 LUFS |
| 小白debug 前 90 s（参考 B） | 65.1% (293/450) | 5.419 | 1.8 s（82.8–84.6） | 44 | −13.7 LUFS |

### 2.3 带时间戳拆解（1 fps 抽帧 + 交界帧复核）

**临时对照 v4.2（未来智能，30.4 s）**

| 时码 | 画面 | 可借鉴 / 问题 |
|---|---|---|
| 00:00–00:02 | 固定画布：标题「推理请求为什么要等？」+「等待区 / 处理位(01) / 单处理位·示意」；02 徽章 02 s 进入等待区 | 同屏立刻给出问题与约束；**问题**：三张卡片 16 s 外形不变 |
| 00:03–00:05 | 副标「一号占用处理位 / 二号留在等待区」，进度线几乎不动 | 一句话立规（单处理位） |
| 00:05–00:08 | 副标「二号开始等待 / 看一号何时放行」 | **问题**：连续 3 s 主体近静止 |
| 00:08–00:10 | 「一号用 4 秒 / 第 4 秒才接手」；**交接发生在 9.6–9.9 s** | 秒数徽章 + 进度线把口径讲清 |
| 00:11 | 「4 − 1 = 3 秒」 | 减法直接上屏，可复算 |
| 00:12–00:14 | 「对照复位」把 02 放回等待区，01 重新占位 | 变量对照讲得清；**问题**：静音首看易误读为「回退同一次请求」 |
| 00:14–00:17 | 「第 6 秒才接手」；16.8 s 状态卡变为「等待 3 秒 → 5 秒」 | 第二次交接可追踪 |
| 00:17–00:20 | **17.0–17.2 s 整屏替换为图表**「02 号的等待区间」+ 输出表逐行亮起 | **问题**：整块换页 = 丢焦点的翻页感 |
| 00:21–00:23 | **1 秒竖向到达线**共用；22.2–23.8 s 近静止 1.6 s | 共用到达线是全片最清晰的「同尺」证据 |
| 00:24–00:29 | 仅换副标：先到先服务 / 到达时刻相同 / 排在第二可能还要等 / 队序相同等待不同 | 收束成可带走规则；**问题**：末 5 秒只换字幕，无行动钩子 |

**临时对照 1024 v5（42.63 s）**

| 时码 | 画面 | 可借鉴 / 问题 |
|---|---|---|
| 00:00–00:06 | 标题「画面为什么会跳？」；**A 切构图 / B 固定构图** 双窗同源对拍；黄色 02 徽章 | 双窗 A/B 标签是强手法 |
| 00:07–00:14 | 顶标「同源 · 同步回放」；「上面刚一切，你的眼睛得重新找二号」 | 直击丢焦点 |
| 00:15–00:18 | **15.0 s 大跳切（MAD 13.63）** → 单窗「采样框 · 固定构图」+ 读数 | 用实测数字替代形容词；ROI 框可审计 |
| 00:19–00:26 | 相邻帧同框比较；08.33 s / 第 249 帧读数 | 口径透明 |
| 00:26–00:29 | 三个切点并列（12.60 s / 第 377→378 帧） | 证据密度高 |
| 00:30–00:34 | 「读数的边界」——**29.8–34.2 s 近静止 4.4 s** | **问题**：超 1024 DNA 2.5 s，是 v5 的 FAIL 点 |
| 00:35–00:38 | 「二号接手」回到 A/B 双窗 | 回扣开场 |
| 00:39–00:42 | 「静音复看」；34.8 s 第二次大跳切（MAD 14.46） | 片尾把自检任务交给观众 |

**抖音参考 A「AI趋势报」（1024 参考，67.245 s，16:9）**

| 时码 | 画面/手法 | 可迁移点 |
|---|---|---|
| 00:00–00:04 | 大字标题卡 +「渐变紫」「毛玻璃」花字逐秒叠加、箭头指向卡内 | 先给反例再抛痛点；每秒都有变化 |
| 00:04–00:07 | 真实 GitHub 页**透视倾斜**推入并回正；06–07 同屏两页 | 用真实页面而非示意图；同屏交代比较对象 |
| 00:08–00:11 | 两窗并排（README 列表 + 23 条命令表）缓慢缩放/滚动 | 两列对照 + 局部放大 |
| 00:12–00:23 | 单窗 repo 页持续推拉/滚动到 README 段落，局部特写 | 用滚动 + 推近制造连续运动 |
| 00:24–00:34 | 真实落地页 demo 卡片轮播全屏 | 用成品效果演示替口播举证 |
| 00:35–00:44 | 第二个 repo；右侧文件列表滚动 + 底部命令表特写 | 同结构复用于第二个对象 |
| 00:45–00:57 | 真实 web demo 交互演示（滑块/按钮/状态切换） | 对比后一句话沉淀为分工 |
| 00:57–01:03 | 插入 Tom & Jerry（第三方版权）→ 片尾 CTA | 片尾收束必须有；**影视片段不可迁移** |

**抖音参考 B「小白debug」（未来智能参考，787.735 s，本轮只分析前 90 s）**

| 时码 | 画面/手法 | 可迁移点 |
|---|---|---|
| 00:00–00:04 | 像素风片头 + 游戏 HUD | 统一视觉语言，一个角色贯穿 |
| 00:04–00:09 | 像素办公室 → 开源大模型机柜 → DEPLOY OK → 用户请求气泡 | 角色遭遇开场，先立处境 |
| 00:09–00:14 | 真实 Python 代码逐行高亮 + Loading 100% | **真实代码片段**入画 |
| 00:14–00:19 | 手机 Chat ↔ 服务器，虚线出向 → 回包 → 对勾闭环 | 同一画面元素不变、状态推进（零清屏） |
| 00:20–00:23 | GPU×1 + 请求队列，**时钟 04s→07s→10s 继续跳**、队列变长 | 用仍在走的时间 + 增长队列把问题变可见 |
| 00:24–00:27 | 「+1 GPU」被红叉划掉 | 先排除错误解法 |
| 00:28–00:39 | 分层框图逐层增删；vLLM 方块楔入模型与显卡之间 | 一句话定位 + 画面即证明 |
| 00:39–00:44 | 显存/算力利用率进度条涨满 +「性能 ×倍数」 | 进度条把收益量化 |
| 00:47–00:54 | 真实终端日志（`vllm serve …`、`/v1/chat/completions`）+ OpenAI API 框 | **真实命令与日志**入画 |
| 00:59–01:03 | 四个组件图标逐个亮起勾选 | 具名部件预告后文 |
| 01:03–01:30 | 像素宝箱 + 知识区：token 逐字揭示 | 每秒元素长出/移位 |

**取用边界**：只取「方法」（每秒状态变化、同尺对照、真实素材入画、先反例后方案、片尾出口），不复制参考画面/音轨/角色/影视片段；本轮 1024 没有真实录屏，因此只采用「自制对照 + 明确标注」的诚实版本，不假装真实操作。

## 3. 引擎决策表、退役清单与完整可复跑制作链路

### 3.1 八项引擎决策表（最终建议；主链接管仍待用户按 ADR-023 具名拍板）

| # | 引擎（本机/锁版本） | 决策 | 依据（本轮/前轮实测） | 条件与备注 |
|---|---|---|---|---|
| 1 | **HyperFrames**（实渲 0.10.75；Node 26、Chrome 160.0.8195.44；Apache-2.0；仓内生产导入锁仍写 0.8.222） | **主链（建议）** | 两账号最终片都由同一份 shot spec 渲出；连续画布（HTML/CSS/GSAP，暂停时间线逐帧捕获）、可变字重、`<video>` 播放窗与 `<img class="clip">` 冻结窗、对象关键帧与时钟 tick 全部可用；本轮 FI 渲染 171.5 s / 1547 帧、1024 见 §4；活跃度：FI 129/257、1024 见 §4；无报错、BT.709 完整。已在 `engine_registry`/`production_gates` 加依赖探测（CLI+node+GSAP+字体），缺任一在预检拒绝 | 需把生产导入锁 0.8.222 与实渲 0.10.x 对齐（或由 ADR-023 决定导入路径）；运行时在 `D:/Toolchains/hyperframes/0.10.75`（环境变量见 §4.5） |
| 2 | **Pillow + FFmpeg**（Pillow 12.3.0 / FFmpeg 8.1.1） | **专项留用**：同 spec 等价渲染、发布前独立验证、无 Node/Chrome 环境的离线回退 | 两账号最终片同样由其渲出（FI 103.9 s / 1547 帧；1024 50.5 s / 1382 帧），与 HF 同一 spec、同一版式、同一证据绑定；零额外运行时（Python + Pillow + ffmpeg）；字重已用变量字体轴对齐 HTML；`static_hold_limit` PASS | 不承担主链的日常渲染：逐帧 PIL 绘制在字重/抗锯齿与未来 CSS 级效果上不如浏览器引擎灵活；作为独立校验器保留 |
| 3 | **Remotion**（`remotion-film` 4.0.551，React 渲染；另有 clip 契约 `remotion`） | **专项留用**：需要 React 组件生态或单镜复用时的第二渲染器 | 两账号最终片由其渲出（§4；速度最慢，本轮 FI/1024 耗时见 §4.2；输出 `yuvj420p` 需 `_normalize_bt709` 归一，已内置）；许可证：个人/≤3 人组织免费、卖衍生品不允许 → 本 solo 仓库可用但不能作为唯一主链假设长期合法 | 仅在需要 React 组件/交互式镜头时引入；不作为账号级「最佳引擎」（H6 仍无证据） |
| 4 | **Manim**（锁 0.22.1；MIT；隔离 venv 已丢） | **暂停待补测** | 本轮 `NOT_RUN`（`CONTENTOPS_MANIM_PYTHON` 指向的 venv 不存在，probe 不可用）；Round 1 记录其定位为公式/几何专用，不适合通用流程 | 重建隔离 venv（需授权）后，用同一 shot spec 的非 MathTex 镜头补测；只作公式/几何专项 |
| 5 | **Motion Canvas**（锁 3.17.2） | **建议退役** | 无无头 CLI，视频导出必须打开编辑器手动导出（probe `EXPORT_MODE: EDITOR_EXPORT_REQUIRED`，Round 1/2 一致） | 无人值守/可复跑链路的硬约束不满足；如将来有官方无头导出再复议 |
| 6 | **Huashu Art Motion**（要求 1.2.0；共享 skill store） | **暂停待补测**（旧自动规划卡片模板退役） | 本轮 `NOT_RUN`（未实渲；Round 1 记录其为项目级 film 契约、需 script/claims/assets；旧 DNA 默认绑定已删除；Round 1 8 s 样片展示的自动规划卡片模板静止/空白已被退役） | 若重测：用同一个 shot spec 或同一输入对照；不恢复 DNA 默认绑定 |
| 7 | **Huashu Motion**（锁 0.3.1；上游 0.6.1） | **暂停待补测** | 本轮 `NOT_RUN`（自动入口需手动 film 授权；只做 transform 动画，与 HyperFrames 时间线高度重叠） | 需手动授权并说明相对主链的额外能力后再复议 |
| 8 | **Easel**（v0.3.0 pin `bb3c8ff`；v0.2.1 rollback 树） | **v0.3.0 暂停待补测；v0.2.1 建议退役** | 本 worktree 无 `.runtime/easel-v030`，`resolve_easel --offline` BLOCKED；本轮 `NOT_RUN`。ADR-023（v0.3.0 仍是文档中的生产合成器候选）未决；v0.2.1 无 tree digest、仅回滚角色 | v0.3.0 只在用户批准 ADR-023 并安装运行时后，作为**合成器**（不是 shot-spec 渲染器）参与对照；v0.2.1 无独立存在理由 |

> 附注（合成器）：本轮可执行的最终合成器是 `scripts/engine_render.py --compose`（FFmpeg 8.1.1，libx264 + AAC 160k + `setparams` BT.709 tv）。它是**实验/当前可执行**合成器；生产合成器（Easel vs 其它）仍是 ADR-023 的具名决策，本轮不代签。

### 3.2 退役的模板 / 转场 / 效果清单

| # | 退役项 | 对应样片 / 证据 | 失败环节 | 接替方案 | 维护成本 | 恢复条件 |
|---|---|---|---|---|---|---|
| 1 | 「单镜短片（5 个作坊）+ 拼接台硬切」整条拼贴链 | v4.2 30.4 s（17.0–17.2 s 换页）、v5 42.6 s、Round 1 8 s 样片（两个引擎都是「静态卡片 + 40% 空白」） | 每镜重置 → 物理上必然的翻页感；跨镜无锚点对象 | **单一连续 shot spec**：同一画布上 stage 对象/时钟 + media 窗口 + caption_events，由任一 shot-spec 引擎整片渲染 | 中（原链路需 Easel runtime pin、5 个 adapter、多 manifest 对账） | 仅当 ADR-023 具名批准切换合成器，且「连续画布 vs 拼接」受控对照显示拼接更好；当前不恢复 |
| 2 | 「整屏替换（replace）」切页转场 | v4.2 17.0–17.2 s 队列图→图表整块替换；v5 15.0 s/34.8 s 大跳切（MAD 13.63/14.46） | 观众必须重新找焦点；「翻页感」主要来源 | 同一画布对象状态推进（01/02 位移动画、进度条、模型时钟）与连续媒体窗 | 低（已无专用代码，仅旧模板习惯） | 只有同一对象无法连续表达且受控 A/B 证明替换更好时 |
| 3 | Huashu Art Motion 自动规划卡片模板（`t2_keynote_ui` / `y3_whiteboard` 卡片、`fade_in/out`、`crossfade`、`arrow_flow`、`node_highlight_switch` 旧 `motion.allowed` 白名单） | issue #550 §四；Round 1 8 s 样片「静态卡片 + 长静止 + 中部空白」 | 均匀淡入 + 同卡换字 = AI 味/模板感；没有状态推进 | shot spec 的 `stage.objects` 关键帧、`ticks`、`progress`、`text_events`、`media` 播放/冻结窗 | 中（skill 1.2.0 + adapter + 手动授权） | 重建 runtime 并用同一 shot spec 对照证明其模板更优；当前不恢复 |
| 4 | 逐镜 clip 模板（`rag_flow` / `annotation` / `title_card` 等 4–8 s 静音小片，`remotion` clip 引擎路径） | Round 1 报告「5 个单镜短片作坊」；`animation_backend.py` | 单镜与整片主时间轴/字幕/旁白脱节；跨镜视觉不统一 | 整片 shot-spec 连续渲染；需要 React 组件时用 `remotion-film` 同 spec 或作为专项单镜 | 中 | 需要单镜组件复用并逐镜回执时；作为专项而非主链 |
| 5 | 等长机械句间停顿（固定 0.62–0.84 s 尾白）与 2.4–4.8 s 长句停留 | machine benchmark D04 / MB-09；Round 2 FI 3.0–9.4 s 近静止 6.4 s、37.0–40.2 s 3.2 s；1024 35.0–38.2 s 3.2 s | 节奏呆板（AI 朗读味）+ `static_hold_limit` FAIL | 短句（≤9 字）、0.14 s 句间、每句状态线/时钟 tick/对象推进；SAPI 仍偏机械，待真人录音 | 低（合成与构建脚本） | 真人录音或授权声轨就绪后按同一 spec 重排；旧固定尾白不恢复 |
| 6 | 无差别单一样式烧录字幕（`<hl>` 关键词高亮 `DECLARED_NOT_RENDERED`） | D08 / MB-07；T5 已有两份隔离实渲（authored-ASS 与 Remotion 原生词高亮）但未拍板 | 缺少类似标杆的大字视觉抓手；DNA 承诺未兑现 | 待 T5 具名决策后接入 shot spec 的 `caption_events`（词级样式）；本轮未改 | 中（ASS 写入器或引擎字幕层） | T5 决策 + 实现 + 复核；当前保持原样并标 NOT_RUN |
| 7 | 旧 DNA 绑定引擎的默认后端（`visual.motion.motion_profile.backend = huashu-art-motion`） | Round 1 报告（已从两份视频 DNA 删除） | 换引擎被 DNA 否决或触发 `MOTION_DNA_CONFLICT`；实际只有一条链能跑 | 引擎注册表 + 显式选择（project/intent/shot）；DNA 只保留视觉约束；`resolve_motion_backend` DNA 只记录 | 低 | 不恢复（#550 解耦决定） |
| 8 | 1024「自制诊断动画」被当作真实证据使用 | Round 2/3 1024 候选（`source-a-cut.mp4` / `source-b-flow.mp4`）；Audit 2 必 5；DNA `real_source_ratio_min_70` | 真实素材覆盖 0%，不能作为传播证据 | 本轮成片保留为**内部对照**并在画面/字幕标「自制对照」「不是线上录屏」；正式片须接入授权录屏（`capture-plan` → `sources/assets.json` → claims → `qc_video`） | — | 获得真实录屏授权后按正式项目链替换；未获批前不恢复「当真实证据」用法 |

### 3.3 完整可复跑制作链路（谁负责什么）

```
输入（engine-neutral）
  shot spec JSON  ── 主时间轴（唯一）：text / data / stage(stage.objects, ticks, progress, text_events, lanes)
                    / media(from_frame,to_frame,source_frame|source_start_frame,crop,rect,badge,border)
                    / typography / layout / caption_events(毫秒) / palette / safe_area / evidence_refs
  旁白 WAV + SRT + timeline  ── 由本地 SAPI 合成（或后续真人/授权录音替换）；caption_events 与 SRT 同源同毫秒
  证据文件（repo: project://...）
      1024：projects/e2e-1024-edit-evidence/sources/frame-pixel-measurement.json + source-a-cut.mp4 + source-b-flow.mp4
      未来智能：projects/e2e-fi-fifo-evidence/sources/replay.json
        │
        ▼  validate_shot_spec → validate_evidence（缺文件/哈希不符/交换 A/B/错帧/错裁切/改读数/改表行/badge 不符 → EVIDENCE_MISMATCH，渲染前拒绝）
主画面渲染（同一 spec，换引擎只改 --engine 或 project.yaml motion.backend）
  ┌─ 主链（建议）：HyperFrames 0.10.75  shot-spec adapter（scripts/engine_render.py --engine hyperframes）
  ├─ 等价/验证/回退：Pillow 12.3.0 + FFmpeg 8.1.1（--engine pillow-ffmpeg）
  └─ 专项：Remotion 4.0.551（--engine remotion-film）
        │  回执 contentops.engine-receipt/v1：engine/version/adapter/inputs_sha256/evidence.media[]/pure_picture/output/timing
        ▼
最终合成（当前实验合成器）：scripts/engine_render.py --compose --clips <pure.mp4> --audio <voice.wav> --out <final.mp4>
  （FFmpeg：libx264 + AAC 160k 单声道 + BT.709 tv；字幕已由 spec 画入画面，SRT 另行交付）
        │  合成回执（clips/audio/subtitles SHA、compositor、engine_version、output）
        ▼
验收：scripts/video_eval.py <final.mp4> --account <slug> --json（rubric 1.0.0）+ 360px 抽帧目检
        │  production_ready=false / publish_authorized=false / human_review NOT_RUN（具名人审另记）
```

- **谁负责主要画面**：主链建议 HyperFrames 0.10.75 的 shot-spec adapter；Pillow+FFmpeg 是同一 spec 的等价实现（本轮两者都出最终片）。
- **谁负责最终合成**：当前可执行合成器 `engine_render.py --compose`（FFmpeg 8.1.1）；生产合成器按 ADR-023 待定（Easel v0.3.0 本轮 NOT_RUN）。
- **谁掌握主时间轴与字幕**：shot spec 唯一掌握；`caption_events` 来自实测旁白起止毫秒，SRT/timeline 与它同源；不存在第二时间轴或逐镜拼接。
- **何时值得引入第二个引擎**：① 发布前对关键成片做一次**独立引擎复渲**（如 Pillow 交叉验证 spec 不依赖特定渲染器）；② 主引擎运行时缺失的离线环境（Pillow 回退）；③ 需要特定能力（公式/几何 → Manim；React 组件 → Remotion）的镜头——都走同一 shot spec + adapter + 统一回执；**不是**为了观感差异或临时混剪。

## 4. 两个账号的最终成片、对拍样片与验收回执（2026-12-31 实测）

### 4.1 内容与证据绑定

| 账号 | 成片 | 时长 / 帧 | 句数 / 镜头 | 证据绑定（渲染前校验，渲染后核对解码） |
|---|---|---|---|---|
| `x-superplay-future-intelligence` | `fifo-film-r3`（单处理位 FIFO 模型：01/02 两个请求，实验 A 服务 4 s、实验 B 服务 6 s，到达都是第 1 秒，等待 3 s → 5 s；`python replay_fifo.py`；范围「单处理位排队模型，不等于线上实测」） | **51.567 s** / 1547 帧 | 36 句 / 6 轮对象推进 + 6 个槽位的模型时钟（1.2 s/格）+ 每句一条状态线 | `evidence_refs: project://projects/e2e-fi-fifo-evidence/sources/replay.json`（渲染回执记 SHA）；面板行与请求号分开：`实验 A · 一号 4s → 到 1s · 接 4s · 等 3s`、`实验 B · 一号 6s → 到 1s · 接 6s · 等 5s` |
| `x-superplay-1024` | `continuity-film-r3`（A 切构图 / B 固定构图 双窗同源回放；3 个切点 × 切前/切后 × A/B 共 12 个冻结采样帧 + 第一切点 4 步特写 + 读数表；明确写「自制对照」「不是线上录屏」） | **46.067 s** / 1382 帧 | 31 句 / 50 个媒体段（20 个冻结帧段 + 30 个播放子段，帧区间合并覆盖 `[0,1382]` 无空隙） | `data.measurement` 绑定 `project://projects/e2e-1024-edit-evidence/sources/frame-pixel-measurement.json`（crop `[72,365,930,785]`、sample `[228,194]`、帧 126/250/378 → 12.9646/4.9288、18.7637/4.7527、15.5141/0.0000）；`first_asset: source-a`（SHA `1303950d…`）、`second_asset: source-b`（SHA `945785d7…`）；每个冻结段按 `source_frame` 精确解码，回执 `evidence.media[]` 记 `source_frame / pts_ms / decoded_rgb_sha256 / decoded_png_sha256(HF/Remotion) / asset_sha256 / badge / reading` |

- 旁白：两片均为本机 SAPI 普通话 Kangkang（本地、离线）；`voice.wav` SHA-256 前缀 FI `0b6ae8bd…`、1024 `a1f49746…`；`zh.srt` 与 `spec.caption_events` 同源同毫秒（36 / 31 条）。转写文本见交付目录。
- 调色板与字幕：`palette` 取账号 DNA `motion_profile.palette`（bg `#0F1117`、surface `#161B26`、ink `#F1F5F9`、sub `#94A3B8`、accent `#38BDF8`；`accent2` 用 DNA `ink` `#F1F5F9` 以保证灰阶对比）；`caption_px 47`、`safe_area bottom_pct 6.25`（=120 px/1920）、`left/right 7%`，均与 DNA `caption_style` 对齐。

### 4.2 三引擎渲染与合成（同一 spec、同一旁白、同一证据）

| 账号 | 引擎 / 版本（adapter） | 浏览器 | 渲染耗时 | 纯画面 SHA-256（前 16） | 成片（合成后）SHA-256（前 16） | 证据绑定段数 |
|---|---|---|---:|---|---|---:|
| 未来智能 | pillow-ffmpeg / Pillow 12.3.0（adapter `pillow-ffmpeg`，FFmpeg 8.1.1） | — | 103.9 s | `369e32e6831e1250` | `ff93bb445cefe615` | 0（无媒体段） |
| 未来智能 | hyperframes / 0.10.75（adapter `hyperframes`） | Chrome `160.0.8195.44` | 171.5 s | `0a61ce7bd73875f1` | `a34a74a18cbd036a` | 0 |
| 未来智能 | remotion-film / 4.0.551（adapter `remotion-film`） | Chrome `160.0.8195.44` | 218.0 s | `8b38161d4490c0bb` | `3836d106161219fc` | 0 |
| 1024 | pillow-ffmpeg / Pillow 12.3.0 | — | 50.5 s | `e2f5d8046b891107` | `a2410ad55bfc8b96` | 50 |
| 1024 | hyperframes / 0.10.75 | Chrome `160.0.8195.44` | 254.6 s | `a1de31e01fe496be` | `612a69e5c926f109` | 50（含 20 个冻结帧 PNG SHA） |
| 1024 | remotion-film / 4.0.551 | Chrome `160.0.8195.44` | 275.8 s | `023b0c335380cff3` | `d30f3b6890a10332` | 50（含 20 个冻结帧 PNG SHA） |

全部 6 条：1080×1920、30/1 fps、H.264/yuv420p、BT.709 三元组 + tv、AAC 48 kHz 单声道；`ffmpeg -xerror` 全量解码通过；同账号三引擎合成后解码 PCM 哈希相同（FI `88f5b33a5fb313e1`、1024 `fd40778c9263ef9f`）；`video_eval` 使用已提交 rubric 1.0.0。单次耗时只作记录，不据此跨账号排序（同一引擎在两账号的快慢顺序相反）。**未做**：同引擎模板消融、连续 vs 拼接正式对照。

### 4.3 客观指标（成片时码；5 fps / 90×160 灰度 MAD；`video_eval` rubric 1.0.0）

| 成片 | 活跃帧比例 | 最长近静止（成片时码起点） | 平均 MAD | 大跳切 | LUFS-I / 真峰 | `video_eval` |
|---|---:|---:|---:|---:|---|---|
| 未来智能 · pillow-ffmpeg | 30.7% | **1.0 s**（0.0） | 0.348 | 0 | −21.1 / −1.9 dBTP | **PARTIAL** |
| 未来智能 · hyperframes | 50.2% | **1.0 s**（0.0） | 0.456 | 0 | −21.1 / −1.9 dBTP | **PARTIAL** |
| 未来智能 · remotion-film | 50.6% | **1.0 s**（0.0） | 0.444 | 0 | −21.1 / −1.9 dBTP | **PARTIAL** |
| 1024 · pillow-ffmpeg | 36.2% | **1.4 s**（24.6） | 0.655 | 0 | −21.7 / −2.0 dBTP | **PARTIAL** |
| 1024 · hyperframes | 45.9% | **1.2 s**（23.2） | 0.792 | 0 | −21.7 / −2.0 dBTP | **PARTIAL** |
| 1024 · remotion-film | 46.7% | **1.4 s**（36.6） | 0.778 | 0 | −21.7 / −2.0 dBTP | **PARTIAL** |

`video_eval` 明细（6 条相同）：`full_decode / audio_present / duration_range / static_hold_limit / active_frame_ratio / uniform_mechanical_pauses / audio_loudness / color_metadata / fps_target / canvas_target` 全 **PASS**，仅 `loudness_advisory` **PARTIAL**（advisory：−21 LUFS 接近阈值，非硬失败）。对照：Round 2 六条全部 `FAIL`（`static_hold_limit`），DIFF 来自分镜节拍（短句、每句状态线、模型时钟、按句切分并改标签的播放窗、只取有运动的源片段、媒体段连续覆盖），不是引擎或阈值改动（阈值/ rubric 未改）。

### 4.4 360px 静音目检与跨引擎一致性（实测）

- **未来智能 @360px**：标题/副题/面板三行/状态线/badge/字幕均可读；01（DNA accent 青）与 02（DNA ink 近白）在等待区/处理位间移动，模型时钟「秒」沿 0–6 s 标尺每 1.2 s 跳一格并在每轮复位；每句一条状态线（如「实验 A：01 用时 4 秒」「实验 B：02 等待 5 秒」「02 等待 = 6 − 1 = 5 秒」）。已知小问题：状态线偶尔与 1 s 到达线叠压（文字在线上方，可读）；结论行「到达相同 · 等待多 2 秒」全片常驻；下方 `python replay_fifo.py`、两条等待条与面板较紧凑。
- **1024 @360px**：A/B 播放窗（badge 随句变化：如「A 切构图 · 只盯黄色二号」）、冻结窗（「B 固定构图 · 切后 · 第 250 帧」）与读数表（04.20s·帧 126 / 08.33s·帧 250 / 12.60s·帧 378）上下相邻可辨；phase 边界 8.4 s（播放）→ 8.6 s（冻结）无残留空框（HF 边框修复实测）；窗口内源片自身的小字（等待队列/任务编号）在 360px 仍偏小（源片分辨率决定，未改源片）。
- **跨引擎一致性**：同一时刻抽帧比较 Pillow vs HyperFrames（270×480 灰度 MAD）在 5 个时间点约 6.4–8.6（主要来自文字抗锯齿/字重与视频解码差异），layout/对象/读数一致；HF vs Remotion 同刻帧 270×480 灰度 MAD 约 2.7–3.8（两者同为浏览器渲染，更接近）。1024 冻结帧解码哈希 Pillow 与 HF 相同（如 f125 `a6e53437…`）；HF/Remotion 落盘 PNG 另有 `decoded_png_sha256`。**未做**：随机顺序盲评与带声主观听审（具名）。

### 4.5 复跑命令（从仓库根目录）

```bash
# 0) 运行时环境变量（HyperFrames / Remotion 需要；Pillow 不需要）
export CONTENTOPS_FONT_FILE="C:/Windows/Fonts/NotoSansSC-VF.ttf"
export CONTENTOPS_HYPERFRAMES_CLI="D:/Toolchains/hyperframes/0.10.75/node_modules/hyperframes/bin/hyperframes.mjs"
export CONTENTOPS_HYPERFRAMES_BROWSER="C:/Program Files/Google/Chrome/Application/chrome.exe"
export CONTENTOPS_GSAP_FILE="D:/Toolchains/hyperframes/0.10.75/node_modules/hyperframes/dist/vendor/npm/gsap@3.14.2/dist/gsap.min.js"
export CONTENTOPS_REMOTION_ROOT="D:/Toolchains/remotion/4.0.551"
export CONTENTOPS_REMOTION_BROWSER="C:/Program Files/Google/Chrome/Application/chrome.exe"

# 1) 渲染（同一 spec，换引擎只改 --engine）
python scripts/engine_render.py --engine pillow-ffmpeg --spec <交付目录>/x-superplay-future-intelligence-fifo-film-r3-shot-spec-2026-12-31.json --out-dir <dir> --output fi-pillow.mp4 --json
python scripts/engine_render.py --engine hyperframes   --spec <同一 spec> --out-dir <dir> --output fi-hyperframes.mp4 --json
python scripts/engine_render.py --engine remotion-film --spec <同一 spec> --out-dir <dir> --output fi-remotion.mp4 --json
# 1024 同理，spec 换 x-superplay-1024-continuity-film-r3-shot-spec-2026-12-31.json

# 2) 合成（旁白 WAV 在交付目录）
python scripts/engine_render.py --compose --clips <dir>/fi-pillow.mp4 --audio <交付目录>/x-superplay-future-intelligence-fifo-film-r3-narration-2026-12-31.wav --out <dir>/fi-pillow-audio.mp4 --json

# 3) 验收
python scripts/video_eval.py <dir>/fi-pillow-audio.mp4 --account x-superplay-future-intelligence --json
python scripts/video_eval.py <dir>/1024-pillow-audio.mp4 --account x-superplay-1024 --json
```

说明：spec 的 `evidence_refs` 指向本仓库 `projects/e2e-1024-edit-evidence/sources/…` 与 `projects/e2e-fi-fifo-evidence/sources/replay.json`（均已在库内），所以从本分支任意 checkout 根目录即可复跑；不依赖 `.scratch/` 的构建脚本（构建脚本只是本轮生成 spec 的过程文件）。完整回执/哈希/命令索引见 `550-round3-manifest.json` 与 `550-round3-acceptance.json`。

### 4.6 交付清单（`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/`）

- 成片 6 条：`x-superplay-{future-intelligence-fifo|1024-continuity}-film-r3-{pillow-ffmpeg-12.3.0|hyperframes-0.10.75|remotion-film-4.0.551}-2026-12-31.mp4`（文件名含账号/引擎/版本/日期），各附 `.receipt.json`（合成回执）与 `.pure-receipt.json`（渲染回执，含证据绑定/纯画面 SHA/耗时）。
- spec 2 份：`…-shot-spec-2026-12-31.json`；旁白 2 份、SRT 2 份、timeline 2 份。
- 联系表：`…-fi-pillow-contact.jpg`、`…-1024-pillow-contact.jpg`（360px，每 2 s 一格）。
- `550-round3-manifest.json`（每条成片：账号/引擎/版本/文件名/sha256/时长/帧数/fps/分辨率/码流/音频/纯画面 SHA/回执/spec SHA）、`550-round3-acceptance.json`（逐条验收：video_eval 明细、活动度、响度、PCM、声明状态）、`550-round3-eval-all.json`。

## 5. 质量结论（哪段达到/超过基准、哪段仍差、为什么、哪些待具名人审）

> 基准仍缺失（H1）；下面「超过/达到」只对**临时对照 v4.2 / v5** 与**抖音参考**的画法比较，不等于用户认可基准。

### 5.1 未来智能（对照：临时对照 v4.2 30.4 s / 参考「小白debug」前 90 s）

- **达到/超过临时对照 v4.2**：最长近静止 **1.0 s**（v4.2 1.6 s，上限 2.0 s）；活跃帧 30.7%（Pillow）/ 50.2%（HF）/ 50.6%（Remotion）vs v4.2 27.8%；状态推进覆盖全片（6 轮对象推进 + 1.2 s/格模型时钟 + 36 条每句状态线），不再有 Round 2 的 3.0–9.4 s（6.4 s）与 37.0–40.2 s（3.2 s）长静止；面板把「实验 A/B」与请求号 01/02 分开，消除了 Round 2 编号混用；`video_eval` 由 FAIL 变为 PARTIAL（全部硬项 PASS，仅响度建议项 PARTIAL）。
- **仍差于参考「小白debug」**：活跃度 30.7–50.6% vs 参考 65.1%；参考用**真实代码片段与真实终端日志**（00:09–00:14、00:47–00:54）承担信息，本片只有模式化的排队画布与命令文字，没有真实代码高亮/日志入画；没有事件音效/BGM；SAPI 合成音（LRA 低、语调平）仍是 AI 味主要来源；每 1.2 s 跳格的时钟与每句状态线是为了满足「≤2 s 状态推进」的设计，节奏偏机械，不如参考的连续叙事。
- **原因**：提升来自 shot spec 的节拍与状态设计（不是换引擎）；剩余差距在素材真实性（真实代码/日志）、人声与声音层次，以及单画布的表现词汇。

### 5.2 1024（对照：临时对照 v5 42.63 s / 参考「AI趋势报」）

- **达到/超过临时对照 v5**：最长近静止 **1.2–1.4 s**（v5 4.4 s，上限 2.5 s）——Round 2 的 35.0–38.2 s（3.2 s）与 v5 的 29.8–34.2 s 长静止均已消失；活跃帧 36.2% / 45.9% / 46.7% vs v5 34.4%；冻结帧改按**精确源帧号**解码，屏显标签与读数表由测量记录生成并逐字段校验（Audit 2 指出的「切前标签绑到切后帧」错误在代码与成片上都不再可能）；媒体段帧区间连续覆盖无轮空间隙；预告/动作/放大窗按句对齐（第 7 句起进冻结帧，第一切点 4 步特写配 12.96/4.93 读数，第 23 句起播放 12.6–15.7 s 的「二号进入处理位」片段）。
- **仍差于参考「AI趋势报」**：活跃度 36–47% vs 参考 74.0%；参考用**真实 GitHub 页/落地页/demo 录屏**与透视推近、局部放大、滚动制造持续运动，本片窗口内是**自制诊断动画**（真实录屏覆盖 0%，DNA 要求 ≥70%），并在画面/字幕明示「自制对照，不是线上录屏」；窗口内源片小字在 360px 仍小；没有封面/真机安全区复核/发布。
- **原因**：真实素材缺失（待用户授权录屏）是主因；其次是单画布+双窗的表现力与 30 句短句带来的节奏机械感。引擎差异不是原因（三引擎差异只在文字渲染/速度）。

### 5.3 仍需具名人审确认的结论

1. 未来智能的「短句 + 每句状态线 + 1.2 s 时钟」节奏是否可接受，还是显得太碎/太机械（主观带声观感）。
2. 1024 以「自制对照、非线上录屏」作为内部最终片的边界是否可接受；正式片必须换真实授权录屏。
3. 声音：SAPI 音的听感是否需要立即改用真人/授权声轨（影响是否值得继续用当前成片做风格验收）。
4. 引擎组合与主链（HyperFrames 主链、Pillow 等价/回退、Remotion 专项）是否由用户按 ADR-023 具名确认。
5. 360px 可读性是否达到账号要求（本轮只做了本地 360px 抽帧目检，没做真机抖音 UI 安全区）。

## 6. NOT_RUN（本轮明确未做）

- 创始人认可的基准片身份（H1）；带声主观盲评与具名 human review；真机平台 UI/安全区实测。
- 1024 真实授权录屏；正式项目 `script/capture-plan.json`、`claims.json`、`qc_video` 回执；1024 `real_source_ratio_min_70` 达标。
- 同引擎模板消融（同一引擎换版式/节拍）；连续画布 vs Easel 拼接的正式对照；随机顺序 360px 静音/带声盲评。
- Easel v0.3.0 / v0.2.1、Manim、Motion Canvas、Huashu Art Motion、Huashu Motion 的实渲；HyperFrames 生产导入锁（0.8.222）与实渲 0.10.75 的兼容性验证；`m5_pipeline` 生产端到端（Easel 缺失，ADR-023）。
- DNA → shot spec 的自动导出（本轮仍由构建脚本填相同数值）；`<hl>` 词级高亮（T5 未拍板）；BGM/SFX。
- Windows/Ubuntu/repo policy CI 推送后复跑；`python scripts/dev_check.py`（提交前运行，结果见 §8）；跨引擎混剪；任何付费 provider；发布。

## 7. 待用户拍板

1. 指认认可的「定时 Codex 成片」文件、SHA 或出处（H1）。
2. 1024 真实操作录屏的授权范围（录什么工具、可展示哪些界面/终端、可用什么旁白）与两账号正式题材。
3. 是否批准按 §3 的引擎决策建立生产主链（HyperFrames 0.10.x 主链、Pillow 等价/回退、Remotion 专项），并对齐 HyperFrames 生产导入锁；生产合成器（Easel vs FFmpeg）另按 ADR-023 具名决定。
4. 是否接受 DNA 字幕 47 px / 垂直 120 px / 两侧 7% 由 `config/accounts/*.json` 自动导出到 spec（本轮按相同数值手工对齐）。
5. 谁来做带声具名盲审（以及是否先换真人/授权声轨再评）。

## 8. 测试与门禁（本轮运行记录）

- `python tests/test_engine_registry.py`：无运行时 **17/17**；带 HyperFrames 0.10.75 + Remotion 4.0.551 运行时 **17/17**（包含三引擎正常入口与同一项目 `pillow-ffmpeg → hyperframes → remotion-film` 切换 + 回滚）。
- `python tests/test_m5_motion_integration.py`：**112 passed**；`tests/test_production_gates.py`：**72 tests OK**；`tests/test_animation_backend.py`：**47/47 ok**；`tests/test_m5_authored_motion_boundary.py`：**7/7**；`tests/test_account_dna.py`：**45 passed, 2 skipped**（Easel catalog 缺失）。
- `python scripts/dev_check.py`：提交前运行，结果见提交信息与 PR 评论。

## 9. 终审整合（2027-01-01 补记）

> 本节是 Round 3 交付的终审补充。Round 3 之后到 Round 15 的补测（H1 基准由用户指认、T5 高亮、安全区重渲、MiniMax 旁白、Host 账本等，见 Round 4–15 报告）与本轮终审整合（安全区版式 + 响度归一 + 终审包）都归到这里；§1–§8 保留 Round 3 原始状态不改写。所有成片仍是内部实验样本：`production_ready: false`、`publish_authorized: false`、`human_review: NOT_RUN`。

### 9.1 两轮审核必改项的最新处置

| 来源 | 项 | 状态 | 证据 |
|---|---|---|---|
| Audit 2 必 1–4 | 1024 精确帧证据绑定；同项目引擎切换；适配器画面差异；双账号节拍重排 | **已修**（Round 3） | §1.1；回归 `tests/test_engine_registry.py` |
| Audit 2 必 5 | 1024 真实授权录屏 | **未修，待用户拍板** | 仍为项目自有诊断动画；`real_source_duration_ratio = 0` |
| Codex 最终审阅必改 1 | 双账号安全区成片 | **已修**（Round 15 + 本轮沿用） | Round 15 重排版式并重渲：`top_240 / bottom_480 / left_180 / right_180 / button_col` 命中 0 帧；本轮终审沿用该纯画面 |
| Codex 最终审阅必改 2 | 响度 −14±1 LUFS、真峰 ≤ −1 dBTP；1024 真实录屏；带声具名盲审 | **响度已修（本轮）**；其余待用户/具名人 | §9.3 归一后两条终审成片 `video_eval` 均 **PASS**；真实录屏与带声盲审 `NOT_RUN` |
| Codex 最终审阅必改 3 | 随交付归档 spec / 旁白 / 字幕 / 源素材清单 / 工具字体摘要 / 复跑入口 | **已修**（本轮） | `final-r3/` 包（含 `manifest.json` 共 43 个文件）：`specs/`（safe-zone + 原始）、`narration/`（原始 + 归一 + 回执）、`subtitles/`、`evidence/sources/` + `sources-manifest.json`、`evidence/tool-digests.json`、`rerun-commands.md` |

### 9.2 终审成片（2026-12-31 交付，2027-01-01 记录）

两条终审成片 = Round 15 安全区 HyperFrames 0.10.75 纯画面 + 本轮归一化旁白，经 FFmpeg 8.1.1 `--compose` 合成。画面未改：解码视频流 MD5 与 Round 15 安全区成片相同（FI `534a9f491f2ddafaa04a6ff6c036c928`、1024 `4af22335bf423434383aa41ee2d34dec`），仅音轨不同。

| 账号 | 文件（`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/`） | SHA-256 | 时长 / 帧 | 画面 | 音频 | LUFS / dBTP | `video_eval`（rubric 1.0.0） |
|---|---|---|---|---|---:|---|---|
| 未来智能 | `x-superplay-future-intelligence-fifo-film-r3-final-hyperframes-0.10.75-2026-12-31.mp4` | `16d9943039a115d9a58c3ad38ea99248c8c37f369959a4e4f184c249e86f62d5` | 51.567 s / 1547 帧 | 1080×1920 / 30 fps / h264 yuv420p / BT.709 tv | AAC 48 kHz 单声道 | −14.8 / −1.4 | **PASS** 11/11 |
| 1024 | `x-superplay-1024-continuity-film-r3-final-hyperframes-0.10.75-2026-12-31.mp4` | `1ab88ba79d14954de1090eea415158f299335e35ea55d2ce401c877997058dbd` | 46.067 s / 1382 帧 | 同上 | 同上 | −14.6 / −1.1 | **PASS** 11/11 |

- 动态指标（画面未改）：FI 活跃 37.7%（97/257）/ 最长近静止 1.4 s / 平均 MAD 0.3456；1024 活跃 36.7%（84/229）/ 最长 1.4 s / 平均 MAD 0.4006；大跳切均为 0。
- 安全区（1 fps 像素检查）：两条 `ink_bbox_union` 均为 x 180–897、y 240–1421；`top_240 / bottom_480 / left_180 / right_180 / button_col` 命中帧数均 0（52 / 46 帧）；`bottom_660` 命中 52 / 46（保守 35% 带内，非硬门槛）。
- 相对 Round 3 原成片（`x-superplay-…-r3-hyperframes-0.10.75-2026-12-31.mp4`，`video_eval` PARTIAL 且六区全部命中）：终审版同时满足安全区与响度建议项。代价是活跃度下降（Round 3 FI 50.2% → 37.7%，1024 45.9% → 36.7%，仍 ≥ 30% advisory 下限），属 Round 15 版式缩小后的取舍，交人判断。
- 三引擎同 spec 对拍样片（Round 3 六条：pillow-ffmpeg 12.3.0 / hyperframes 0.10.75 / remotion-film 4.0.551）保留为选型对照；终审版只重渲 HyperFrames 一版（其他两引擎不重渲）。

### 9.3 响度归一（本轮改动）

- 原旁白（SAPI，`narration/*-original.wav`）：FI −21.1 LUFS / −1.9 dBTP；1024 −21.7 LUFS / −2.0 dBTP（此前 `loudness_advisory` 为 PARTIAL 的唯一原因）。
- 方法：`contentops.media.audio.normalise_speech` 两遍 `loudnorm`，请求目标 `target_lufs=-12.0`、`true_peak_db=-1.6`（FI）/ `-1.3`（1024），再重采样到 48 kHz 单声道 `pcm_s16le`（请求值经校准，使 AAC 编码后仍落在 −14±1 LUFS 且真峰 ≤ −1.0 dBTP）。
- 结果：归一后 WAV FI −14.8 LUFS / −1.5 dBTP、1024 −14.6 LUFS / −1.2 dBTP；终审 MP4 实测 FI −14.8 / −1.4、1024 −14.6 / −1.1。时长与帧数不变（51.567 / 46.067 s；1547 / 1382 帧）；SRT 与 `caption_events` 未改。

### 9.4 终审交付包

`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/`：

- 根目录（按 Round 3 brief 命名）：两条终审 MP4 + 同名 `.receipt.json`（合成回执）+ `.meta.json`（sha256 / 时长 / 帧数 / 分辨率 / 帧率 / 编码 / 色彩 / 音频 / `video_eval` 摘要）。
- `550-round3-final-delivery-manifest.json`（根目录 + 包内文件的 SHA-256 清单）、`550-round3-final-delivery-acceptance.json`（逐条验收：checks 明细、motion、audio、安全区像素、归一化回执、NOT_RUN）、`550-round3-final-safezone-pixel-check.json`。
- `final-r3/` 完整包（含 `manifest.json` 共 43 个文件）：终审 MP4/回执/meta、`pure/`（纯画面 + 渲染回执）、`specs/`（safe-zone spec + `original/` Round 3 spec）、`narration/`（原始 WAV + 归一 WAV + `*-loudness-normalization.json`）、`subtitles/`（SRT + timeline）、`evidence/sources/`（7 个源/测量文件；`sources-manifest.json` 记 repo 相对路径、SHA-256、是否入库；1024 两个源 clip 为项目自有诊断动画、未入库）、`evidence/tool-digests.json`（HyperFrames 0.10.75、Node v26.15.0、FFmpeg 8.1.1、Pillow 12.3.0、Noto Sans SC VF 与 GSAP 文件 SHA-256）、`checks/`（两条 `video_eval` JSON、安全区像素检查 JSON、`safezone_pixel_check.py` 与输入表、360px 联系表与 t12 截帧）、`rerun-commands.md`。
- 对拍样片（保留在 `final/compare/`）：`fi-same-beat-3way-compare.mp4`（HyperFrames 0.10.75 | Pillow 12.3.0 | Remotion film 4.0.551 同节拍并排 1080×640，带原旁白，1547 帧 / 51.567 s）与 `1024-same-beat-3way-compare.mp4`（1382 帧 / 46.067 s）；Round 3 六条三引擎候选在 `final/candidates/`。终审两条成片 = HyperFrames 一版的最新迭代（安全区 + 响度），对拍样片未重渲。

### 9.5 复跑命令（终审版）

完整命令与归一化片段见 `final-r3/rerun-commands.md`；最短路径（从仓库根目录）：

```bash
export CONTENTOPS_FONT_FILE="C:/Windows/Fonts/NotoSansSC-VF.ttf"
export CONTENTOPS_HYPERFRAMES_CLI="D:/Toolchains/hyperframes/0.10.75/node_modules/hyperframes/bin/hyperframes.mjs"
export CONTENTOPS_HYPERFRAMES_BROWSER="C:/Program Files/Google/Chrome/Application/chrome.exe"
export CONTENTOPS_GSAP_FILE="D:/Toolchains/hyperframes/0.10.75/node_modules/hyperframes/dist/vendor/npm/gsap@3.14.2/dist/gsap.min.js"
# 1) 纯画面（spec = final-r3/specs/*-safezone-2026-12-31.json）
python scripts/engine_render.py --engine hyperframes --spec <spec> --out-dir <work> --output fi-safezone-pure.mp4 --json
# 2) 响度归一 → 见 final-r3/rerun-commands.md §2（normalise_speech；FI true_peak_db -1.6 / 1024 -1.3，再重采样 48 kHz）
# 3) 合成
python scripts/engine_render.py --compose --clips <work>/fi-safezone-pure.mp4 --audio final-r3/narration/fi-r3-narration-loudness-normalized-14lufs-2026-12-31.wav --out <work>/fi-final.mp4 --json
# 4) 验收
python scripts/video_eval.py <work>/fi-final.mp4 --account x-superplay-future-intelligence --json
python <package>/checks/safezone_pixel_check.py <package>/checks/safezone-films-input.json <work>/pixel-check.json
```

说明：纯画面重渲是否逐字节一致未验证（Round 3 记录过同日重渲 SHA 不同的情况）；终审包的 `pure/` 与回执是实际合成所用文件。`final-r3/checks/safezone-films-input.json` 指向本机交付目录，换机需改路径。

### 9.6 终审质量结论（不变项与更新项）

- 达到/超过基准：同 §5 的分段结论。对 H1 主基准 `v3-audio-first`（用户指认目录、主基准由制作方选定）仍是 **PARTIAL**：节拍、信息与证据覆盖超过；安全区由 Round 15 修复（本轮沿用）；响度本轮修复后不再低于基准（−14.6~−14.8 LUFS vs 基准 −18.3 LUFS，落在交付建议 −14±1）；仍缺带声具名盲审。
- 仍差：1024 真实录屏覆盖率 0%（DNA 要求 ≥70%）是主因；参考的 3 秒钩子、真实代码/终端日志入画只部分采用；SAPI 合成音仍是 AI 味主要来源；安全区版式缩小后活跃度下降（37.7% / 36.7%）；`bottom_660` 保守带仍命中（参数模型，非硬门槛）；`<hl>` 词级高亮只在 Round 9 的 1024 高亮版本，不在终审两条成片（终审 spec 沿用 Round 3 spec，无高亮）。
- 待具名人审确认：同 §5.3；另加「是否接受安全区版式的活跃度下降（37.7% / 36.7% vs 50.2% / 45.9%）」与「是否接受 −14 LUFS 响度归一后的听感」。

### 9.7 终审 NOT_RUN（在 §6 基础上）

- 带声具名盲审 / 真人签署；真机抖音 UI 安全区复核；1024 真实授权录屏与正式 `qc_video` / claims / capture-plan；正式项目端到端（Easel / ADR-023）；Easel / Manim / Motion Canvas / Huashu 在终审 spec 上的实渲；BGM / SFX；平台发布；`python scripts/dev_check.py` 与 CI（提交后由 PR 复跑）。

### 9.8 本轮变更与门禁

- 仓库内改动：仅本报告（§0 指向本节 + 本节）；无代码改动。本轮开始时 Orca 同时复跑了多个历史轮次提示词（同一 worktree、同一分支），其它会话的文件未纳入本轮提交。
- 交付目录：`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/final-r3/` 与上列根目录文件。
- 门禁：`python scripts/dev_check.py` 与 `gh pr checks 559` 在提交后复跑，结果见提交信息与 PR 评论。

### 9.9 附：终审口径的基准、参考、引擎决策与链路索引

**H1 基准（Round 9 用户指认后更新；取代 §2.1 的「缺失证据」口径）**

- 用户在弹窗中把 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-30/550-fifo-review` 目录指认为 H1 基准证据源；制作方按目录内最新最完整版本选定主基准 `x-superplay-future-intelligence-fifo-v3-audio-first.mp4`（SHA-256 `5adaf10bd5a20bc7c6cffd049e4c783e684fc3771f4c2ab217017d37b24700a5`，762 帧 / 25.400 s / 1080×1920 / 30 fps / AAC 48 kHz 单声道）；`v1-sapi`、`v2-timeline` 为同目录较早版本，`01.mp4` / `02.mp4` 是 18 s 重构图 / 连续构图对照片段。
- v3 带时间戳拆解（1 fps 联系表 + 关键帧）：0.0–3.1 s 提问「推理请求排在第二，要等多久？」；3.1–约 8.1 s 交接规则「只有一个处理位。一号结束，二号才开始。」；约 8.1–13.1 s 基线回放（二号第 1 秒到，一号用 4 秒，二号等 3 秒）；约 13.1–18.4 s 对照回放（一号多用 2 秒 → 二号等 5 秒）；18.4–约 24.4 s 总结（画面主体近静止 → 全片最长 5.8 s）；约 24.4–25.4 s 深绿条「顺序相同，等待时间不同。」。浅米色底、左对齐字幕 y≈62–69%；无模型边界声明与复现命令。完整表见 [Round 9 报告](2026-12-31-round9-retest-report.md) 与 [FINAL-DELIVERY](2026-12-31-FINAL-DELIVERY.md) §1.1。
- 量化（Round 9 复测）：活跃 12.7%（16/126）、平均 MAD 0.283、最长近静止 5.8 s（18.4 s 起）、大变化 0、响度 −18.3 LUFS / −1.5 dBTP；`video_eval`（FI）FAIL：时长 25.4 s 低于 DNA 30 s 下限、静止 5.8 s 超 2.0 s 上限。对 v3 结论仍 **PARTIAL**（节拍/信息/证据覆盖超过；安全区 Round 15 修复、响度本轮修复后不再低于基准；带声具名盲审仍 `NOT_RUN`；整体观感超过基准无证据）。
- 临时对照（非基准）：v4.2（`d30ff809…`，30.400 s；17.0–17.2 s 整屏替换）；v5（`d67be034…`，42.633 s；15.0 / 34.8 s 大跳变，29.8–34.2 s 4.4 s 近静止）。

**抖音参考（只读、本机参考库，受版权保护不进交付）**

- AI趋势报（1024 参考，ID 7647863360217713946，SHA 前缀 `04244005…`，67.245 s / 1920×1080 / 30 fps）：4 s 反例、6–7 s GitHub 页、8–11 s 双窗对比、12–23 s repo 页滚动+放大、24–34 s 落地页 demo、35–44 s 第二个 repo、45–57 s web demo、57–63 s Tom & Jerry（不可迁移）；活跃 74.0%、最长近静止 2.2 s、响度 −22.0 LUFS。
- 小白debug（未来智能参考，ID 7698986937880743211，SHA 前缀 `b83f1c3e…`，787.735 s，只分析前 90 s）：0–4 s 像素片头、4–9 s 角色遭遇、9–14 s 真实代码、14–19 s 手机↔服务器请求线、20–23 s GPU 队列+时钟、24–27 s 排除错误解法、28–39 s 分层框图、39–44 s 利用率进度条、47–54 s 真实终端日志（`vllm serve …`）、59–63 s 组件预告、63–90 s token 知识区；前 90 s 活跃 65.1%、最长 1.8 s、响度 −13.7 LUFS。
- 取用边界：只取方法（每秒状态变化、同尺对照、真实素材入画、先反例后方案、片尾出口），不复制参考画面/音轨/角色/影视片段。

**八项引擎决策（终版见 [FINAL-DELIVERY](2026-12-31-FINAL-DELIVERY.md) §2，本轮未改）**

1. **HyperFrames**（实渲 0.10.75；0.8.222 为兼容基线）：内部主链候选（非生产优胜）——两账号终审成片均由其 shot-spec adapter 渲出。
2. **Pillow 12.3.0 + FFmpeg 8.1.1**：独立复核与显式离线回退（画面等价说法不成立，见 Round 7/9）。
3. **Remotion 4.0.551**：`remotion-film` 留 React 专项；`remotion` clip 契约按模板留用（`comparison` 深色对比度待修）。
4. **Manim 0.22.1**：公式揭示/推导专项，其余模板待修；工具链已归位 `D:/Toolchains/manim/0.22.1`。
5. **Motion Canvas 3.17.2**：编辑器图解专项可用，无官方 headless CLI，不作无人值守主链。
6. **Huashu Art Motion 1.3.2**：整片交付门禁 FAIL → 暂停整片路径；白板按单镜复核。
7. **Huashu Motion 0.3.1**：手写 GSAP 单镜试验；重调节奏可过官方 `om qa`；暂停作为通用候选。
8. **Easel**：v0.3.0 仅作评估用合成器（ADR-023 未决）；v0.2.1 已按 Round 10 退役并删除回滚树。

**完整可复跑制作链路（终审版）**

```
输入（引擎中立）：shot spec（主时间轴唯一：text/data/stage/media/caption_events/typography/layout/palette/safe_area/evidence_refs）
  + 旁白 WAV（原始→响度归一）+ SRT + 证据文件（project://…）
   → validate_shot_spec / validate_evidence（交换 A/B、改读数、错帧、错裁切、改 badge → EVIDENCE_MISMATCH）
   → 主画面：HyperFrames 0.10.75 shot-spec adapter（换引擎只改 --engine：pillow-ffmpeg / remotion-film 同一 spec）
   → 最终合成：scripts/engine_render.py --compose（FFmpeg 8.1.1，libx264 + AAC 160k，BT.709 tv）
   → 验收：scripts/video_eval.py --account <slug> --json + 1 fps 像素安全区检查 + 360px 抽帧目检
   → 声明：production_ready=false / publish_authorized=false / human_review=NOT_RUN
```

- **谁负责主要画面**：HyperFrames 0.10.75 shot-spec adapter（主链候选）；Pillow+FFmpeg 同 spec 等价渲染/独立复核/离线回退。
- **谁负责最终合成**：`engine_render.py --compose`（FFmpeg 8.1.1）；生产合成器（Easel vs FFmpeg）仍按 ADR-023 待定。
- **谁掌握主时间轴与字幕**：shot spec 唯一掌握；`caption_events` 与 SRT/timeline 同源同毫秒；不存在第二时间轴或逐镜拼接。
- **何时值得引入第二个引擎**：发布前独立引擎复渲复核；主引擎运行时缺失的离线回退；特定能力镜头（公式/几何 → Manim，React 组件 → Remotion）；都走同一 shot spec + adapter + 统一回执；不为观感差异或临时混剪引入。
