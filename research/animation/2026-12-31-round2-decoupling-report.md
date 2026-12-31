---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 2 · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 2：解耦后的正常入口、双账号完整候选与三引擎同题对拍（2026-12-31）

> 口径：按 [解耦实验设计](2026-12-31-decoupling-experiment-plan.md) 与 [Audit 1](2026-12-31-audit-round1.md) 执行。本轮所有「实测」均为 2026-12-31 在本 worktree `feat/550-round2-material` 上跑出；没跑的写 `NOT_RUN`。所有成片/样片是**内部实验样本**：`production_ready: false`、`publish_authorized: false`、`human_review: NOT_RUN`，不是发布件。成片、回执、spec、联系表在 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/550-round2/`（清单 `round2-manifest.json`）。本地过程文件在 `.scratch/spikes/round2/`（gitignored）。

> **审计与后续（补记）**：本报告是 Round 2 的原始交付（提交 `9462b15c`）。[Audit 2](2026-12-31-audit-round2.md) 对其判 **FAIL**；阻断项已在 [Round 3 最终报告](2026-12-31-round3-final.md) §1.1 修复（1024 冻结帧按精确源帧号解码并绑定记录；同项目三引擎切换与回滚；HyperFrames 播放窗边框独立定时层；节拍重排后 `video_eval` 硬项 PASS）。其后 Round 4–15 继续交付同引擎消融、八引擎评估与主链验收（[FINAL-DELIVERY](2026-12-31-FINAL-DELIVERY.md) · [Round 15 验收](2026-12-31-video-workflow-acceptance.md)）。下表列出 Audit 2 指出的本报告错误值；正文保留 Round 2 当时的实测记录，已就地改正处另标注。

## A. Audit 2 更正（审计指出的错误项）

| 位置 | 本报告原文 | Audit 2 复核结论 |
|---|---|---|
| §0 第 5 条 | 「实测最长近静止 2.4–6.4 s」 | 六条实测最长近静止是 **3.2–6.4 s**（见 §5.3 表）；2.4 s 不在其中 |
| §0 第 4 条 / §6 | 「HyperFrames 最快 ~104 s/1438 帧，Pillow ~193 s，Remotion ~230 s」/「HF 最快，Remotion 最慢」 | 「HF 最快」只适用**未来智能的单次留存计时**；1024 单次留存计时 Pillow 100.1 s、HyperFrames 218.5 s、Remotion 294.5 s，顺序相反。单次耗时只作记录，不据此跨账号排序 |
| §5.3 | 「未来智能 PARTIAL（门槛 50%，advisory）」 | `video_eval` 该项的 advisory 建议线是 **30%**（rubric 1.0.0 `thresholds.active_frame_ratio_min.value = 0.3`）。50% 是 E10 主链 `rhythm_active_frame_ratio` 的 founder-adopted 阈值（`enforced=false`），不是本项建议线 |
| §9 | 「Windows CI 推送后复跑」 | `9462b15c` 的 Windows、Ubuntu、repo policy 三项 CI 均已通过，此条已过时 |
| §5.1 / §7（1024 冻结帧） | 冻结窗标签「切前 f125 / f249 / f377」 | Round 2 的冻结路径把源帧换算成毫秒 `-ss` 取首帧，留存 PNG 实际是**切后** f126 / f378（`-ss 4.167` → f126，`-ss 12.567` → f378）；标签与像素**错绑**，这些冻结帧读数不能作为证据。Round 3 已改为 `select=eq(n,frame)` 精确帧号解码并同绑回执 |
| §5.1 / §7（1024 时间码） | 「17.9–38.3 s 单窗逐帧冻结 12 帧」「38.5–41.8 s 再放；42.1–46.8 s 复现」「46.8 s 起再放」 | Audit 2 抽帧：双窗 38.500–41.820 s；冻结组实际 42.120–46.800 s（42.10 s 仍空场）；46.80 s 尚未再放，实际恢复于 47.060 s；约 17.90 s 转冻结窗后 HF 仍留旧回放框边线（24 s 边框横穿内容），Pillow/Remotion 无此问题（Round 3 已修 HF 边框） |
| §7（未来智能 36 / 42 / 46 s） | 36 s「02 等待、01 处理」；46 s「02 在处理位；「范围：单处理位 FIFO 模型」」 | 36 s 实为 **02 在处理位、01 不在画布**（状态「第 4 秒接手 → wait = 3」）；42 s 为 01 处理、02 等待（一致）；46 s 为 02 处理，范围限制在**底部字幕**，画布状态已回到「第 4 秒接手 → wait = 3」 |
| §7（1024 33–38 s） | 「冻结帧按帧切换（第 378 帧组）」 | 33 s 为 A 切前标签 f377、35 s 为 B 切前标签 f377、38 s 为 B 切后 f378；标签可读但部分冻结像素错绑；字幕约 35 s 已预告再放，实际双窗到 38.50 s 才开始 |

## 0. 结论摘要

1. **正常入口已能换引擎并被 M5 消费（Audit 1 阻断 #2 已修）**：`m5_motion_stage → engine_render.py → generated_clip 登记 → stage_assets → stage_storyboard` 走通；新测试 `test_normal_entry_renders_one_shot_spec_through_motion_stage_to_storyboard` 用**同一项目、同一份 shot spec** 依次跑通 `pillow-ffmpeg`、`hyperframes`（0.10.75）、`remotion-film`（4.0.551）并在每个引擎上断言 45 帧回执与登记。改 `project.yaml` 的 `motion.backend` 即可切换，无代码改动。
2. **两个账号各交出一条 ≥45 s 完整候选，并由 3 个引擎同 spec 渲染**：未来智能 `fifo-film` 47.933 s / 1438 帧；1024 `continuity-film` 50.700 s / 1521 帧。三个引擎（Pillow 12.3.0+FFmpeg 8.1.1、HyperFrames 0.10.75、Remotion 4.0.551 经 `remotion-film` 适配器）输出**同一版式、同一字幕、同一状态时间线**，逐引擎回执记录实际引擎/版本、浏览器、字体、输入哈希、纯画面与合成后 SHA、耗时。
3. **机制性变更**：shot spec 增加 `typography / layout / stage（对象关键帧、时间标尺、到达线、进度、状态文字）/ media（同源视频窗与冻结帧）/ data.measurement`；`validate_evidence()` 在任何一帧渲染前把 `evidence_refs`、`assets.sha256`、`data.measurement`（裁切、采样、逐帧读数 5e-4 容差）与落盘证据对齐，对不上直接 `EVIDENCE_MISMATCH` / `EVIDENCE_MISSING`。
4. **三引擎对照结论（H2/H4/H6）**：同一 shot spec 下引擎差异**只剩渲染器特性**（单次留存计时仅作记录、不据此排序：未来智能 HF 103.6 s / Pillow 193.4 s / Remotion 229.6 s；1024 Pillow 100.1 s / HF 218.5 s / Remotion 294.5 s，快慢顺序相反（Audit 2 更正）；文字抗锯齿/字重：HF/Remotion 用变量字重，Pillow 单字重；视频窗：HF `<video>`、Remotion `OffthreadVideo`、Pillow 逐帧解码）。**观感差距的主因仍是分镜/素材**，不是引擎：三条 1024 成片活跃帧同为 30.0%、最长近静止同为 3.2 s（35.0–38.2 s）；三条未来智能成片除 Pillow 因文字轻渲染把若干字幕切换压在 0.35 MAD 阈值下（活跃 20.9% vs HF/Remotion 28.9%）外，状态时间线完全一致。**没有证据支持为某个账号指定“最佳引擎”**；差异是运维属性（依赖、速度、字重、许可），不是观感。
5. **`video_eval` 仍全部 FAIL**：`static_hold_limit` FAIL（未来智能上限 2.0 s、1024 上限 2.5 s；实测最长近静止 3.2–6.4 s（Audit 2 更正：原写 2.4–6.4 s）），`uniform_mechanical_pauses` PARTIAL，`loudness_advisory` PARTIAL；其余（完整解码、音轨、时长范围、亮度合规、色彩元数据、fps、画布）PASS。这是**分镜节拍**问题（长停留段 + 合成旁白等距停顿），Round 3 需按实测语音重排节奏；本轮如实记录，不调阈值。
6. **带声主观听审 NOT_RUN**（本会话不能听音频）；已做程序化核对：每个账号三引擎合成后的解码 PCM 逐字节相同（fi `ee233efa…`、1024 `eb06b3c5…`），与 `voice.wav` 同源；字幕事件与 SRT 由同一段实测 TTS 起止生成，数值对齐；响度 −21.0 / −21.3 LUFS-I，真峰 −1.8 / −1.9 dBTP。
7. **已有 E10 工作树差异已处置**：`config/media/video-eval-rubric.json` 与 `src/contentops/media/video_eval.py` 的未提交“回退”已把 diff 另存到 `.scratch/spikes/round2/preserved-e10-worktree-diff.patch`（sha256 `bd41ea56…`）并把两文件恢复到 `HEAD`；本轮全部 QC 使用**已提交的 founder-adopted E10 阈值**（含 `static_hold_limit`）。
8. **Windows CI 红灯**：`tests/test_visual_qc_states.py::test_rejects_incomparable_samples_and_drift` 的漂移 fixture 改为比较 `resolve()` 后路径并断言改写确实发生；本机 31/31 PASS。**Windows CI 本身待推送后复跑**（见 NOT_RUN）。

## 1. Audit 1 逐条处置

| # | Audit 1 要求 | 处置 | 证据 / 位置 |
|---|---|---|---|
| 必 1 | 先修证据再渲：修 1024 时间码/裁切/可解析 `evidence_refs`；把源帧号、两源 SHA、裁切、采样、读数写入同一回执并自动阻断错绑；FI 用同一到达点与等待 3/5 s 驱动，接手时间单独标注 | **接受并修** | `shot_engine.validate_evidence()`（新）：`evidence_refs` 必须解析到仓内文件（`EVIDENCE_MISSING`）；`assets[].sha256` 与文件不符/`data.measurement` 的 crop、sample、逐帧 `first/second` 与测量记录差 >5e-4 → `EVIDENCE_MISMATCH`，在 `render_engine` 探针之前执行，回执写 `evidence:{refs,assets,measurement}`。1024 spec 改为 `frame-pixel-measurement.json`（crop `[72,365,930,785]`、sample `[228,194]`、帧 126/250/378 → 12.9646/4.9288、18.7637/4.7527、15.5141/0.0000），屏上表格逐帧标注帧号；旧错误 `04.20s / 15.59 / 0.00` 已删除。FI spec 绑定 `replay.json`，到达 1 s 同一刻线；等待 3 s / 5 s 由「到达→接手」事件驱动，接手时刻单独成文字事件。测试 `test_evidence_binding_blocks_a_misbound_measurement`、`test_stage_and_media_segments_render_through_the_shot_spec` |
| 必 2 | 证明正常入口能换且能消费：`m5_motion_stage` 统一项目相对 spec；shot adapter 走 `generated_clip` 登记与项目侧回执；对齐注册/执行/preflight；`engine_render` 提供显式合成器与统一回执；生产 Easel 决定交 ADR-023 | **接受并修（Easel 采用仍待 ADR-023）** | `m5_motion_stage.py`：shot-spec 分支把项目相对 spec 解析为绝对路径，并传 `--project/--placement-id/--asset-id/--out-dir work/engine-render/<engine>`；`engine_render.py`：新增 `--project/--placement-id/--asset-id`，输出到 `assets/generated/<engine>/<asset_id>.mp4`，写 `contentops.video-receipt/v1` 侧回执 + `receipts/<engine>-<asset>.json`，调用 `register_generated_clip()` 登记 `sources/assets.json`、`script/assets.json` 与 `work/m45/<engine>-media-manifest.json`；`--compositor {ffmpeg,easel}` 显式选择（`easel` 明确 `COMPOSITOR_UNAVAILABLE`，生产仍走 ADR-023），合成回执补 `compositor` 与 `engine_version`（ffmpeg `8.1.1-essentials_build-www.gyan.dev`）。`production_gates.py`：`motion_choices()` 每次调用读注册表（`make_content.py` 的 argparse 随之），preflight 对已注册 shot-spec 引擎用同一 `probe()` 早失败。`animation_backend.KNOWN_BACKENDS`（Round 1 已改为注册表 clip 契约）不变；新增 `remotion-film` 内置引擎（shot-spec 契约），`remotion` clip 引擎保持不变。测试：`test_normal_entry_renders_one_shot_spec_through_motion_stage_to_storyboard`（3 引擎，含帧数断言）、`test_register_engine_extends_the_choice_without_touching_code` 增补 `motion_choices()` 断言 |
| 必 3 | 清除 Windows CI 红灯；隔离既有 QC 差异；QC 绑定已提交阈值与样片哈希并记录处置 | **接受并修（CI 复跑 NOT_RUN）** | `tests/test_visual_qc_states.py` 漂移 fixture 改为 `Path(path).resolve() == self.second.resolve()`，并断言 `rewritten == [True]`；本机 `python tests/test_visual_qc_states.py` → 31/31 OK。既有 diff 另存 patch（见 §0.7）后恢复 `HEAD`；本轮所有 `video_eval` 使用已提交 rubric，评测用的最终成片 SHA 记在 `round2-manifest.json` 与 `eval-all.json`。Push 后 CI 由 GitHub 复跑（本机无法复现 Windows Runner 短路径环境） |
| 必 4 | 重做能解释差异的对拍：登记官方版本链接/创作者案例/访问日期；锁定旁白 PCM、字幕、字号、帧率、画幅、资产哈希、对象事件、合成条件；同分镜跨引擎 + 同引擎模板消融；带声逐秒盲评；交付可追溯清单 | **部分：跨引擎与可追溯清单已做；同引擎模板消融、带声盲评 NOT_RUN** | 三引擎同 spec（§6）；字号/布局由 spec 的 `typography/layout` 决定并写入 receipt `inputs_sha256`；资产哈希由 `validate_evidence` 校验并入回执；旁白 PCM/字幕一致（同 `voice.wav`、同一 SRT 生成器）。**同引擎模板消融**（同一引擎换模板/版式）本轮未做 → Round 3。**带声盲评**：本会话无法听音 → NOT_RUN，以 PCM/响度/字幕对齐的程序化核对代替（§5.3）。官方链接与访问日期见 §4 |
| 必 5 | 双账号各交一条 ≥45 s 完整候选；FI 连续对象 + 可核工程输入/命令/输出；1024 用授权录屏、同屏/同窗 A/B、证据采样帧与准确读数；项目侧收齐脚本/素材/claim/QC 回执 | **部分：两条 ≥45 s 完整候选已交；1024 的“真实授权录屏”与项目侧 claim/QC 回执 NOT_RUN** | FI 47.933 s：同一排队画布连续对象 01/02（5 次状态推进：到达→接手×2、复算×2、复跑×1）+ 屏上 `replay_fifo.py` 命令、输出行、两条等待条与「到达相同·等待多 2 秒」结论。1024 50.700 s：A/B 双窗同源回放 + 12 个冻结采样帧（逐帧标 `A 切构图 / B 固定构图 · 切前/切后 · 第 N 帧`）+ 三行准确读数绑定 `frame-pixel-measurement.json`。**真实录屏**：本机没有经创始人授权的真实操作录屏，1024 仍用项目自有诊断动画 `source-a-cut.mp4`（`1303950d…`）/`source-b-flow.mp4`（`945785d7…`），**不是真实录屏**；项目侧 Round 2 成片是实验 spec，不新增 `claims.json`/正式 script，`qc_video` 未跑（缺正式脚本/分镜，沿用 FI 交接结论）→ 均 NOT_RUN |
| 建议 | 更正「唯一跑通」、24–29 s 只有字幕变化、参考片边界；`shot_engine` 书面化字形/字号/四侧安全区/条形标签，零值显式 0，360px 最密画面可读性；清单同时存纯画面+合成 SHA、版本、spec 哈希、素材/脚本哈希、日志 | **接受；可读性未宣称通过** | 本报告不再说「唯一跑通」：Round 1 的 pillow-ffmpeg 同样两账号跑通（§0.4）。`resolve_layout()` 四侧独立（`right_pct` 单独生效），`typography` 显式 px；每个条形都有「标签 数值」，零值画 8 px 短桩并写 `0.00`；HF/Remotion 条形标签同步动画。纯画面 SHA 与合成 SHA 均写入回执（`pure_picture` + `output`）与清单。**360px 可读性**：实测 360px 缩图下「等待区/处理位」、时间刻度、表格小字仍偏小（§7），不宣称通过 |

## 2. 假设清单（Round 2 状态）

| # | 假设 | Round 2 结论 | 证据 |
|---|---|---|---|
| H1 | 存在创始人认可的「定时 Codex 成片」 | **仍缺失证据** | 本轮未新增证据；沿用 v4.2 / v5 临时对照口径（非基准） |
| H2 | 上轮成片难看的主因在模板/分镜/素材，不在引擎 | **进一步支持** | 同一 spec 三引擎输出同版式、同状态时间线；1024 三引擎活跃度同为 30.0%、最长近静止 3.2 s；剩余问题（长停留、无真实录屏）在分镜/素材 |
| H3 | 解耦后不改代码可切引擎（≥2） | **成立（3 引擎，含 M5 正常入口）** | 同一 `project.yaml` 换 `motion.backend` 产 3 个渲染；`test_normal_entry_…` 3 引擎通过；`engine_render --engine <E>` 同一命令 |
| H4 | 连续画布引擎比拼接式更能消除翻页感 | **成立已体现在“单一连续 spec”本身，而非引擎类别** | 本轮三条链路都是整段连续画布（无逐镜硬切）；三引擎无翻页差异；此前“翻页感”来自单镜卡片拼接流程 |
| H5 | 缺依赖/运行时缺失在正确环节明确报错 | **成立（含 shot-spec 引擎 preflight）** | `production_gates` preflight 调 `engine_registry.probe()`；`engine_render` 无 HF 运行时 → 退出 2 / `BLOCKED / RUNTIME_MISSING`（测试）；Remotion 未设 `CONTENTOPS_REMOTION_ROOT` → `BLOCKED` |
| H6 | 两账号各有最佳引擎/组合 | **无证据** | 两账号三引擎同 spec 同结果；差异是运维属性（速度/依赖/许可），不是账号观感 |
| H7 | DNA 视觉约束与引擎选择可分开 | **成立（约束以 spec 字段表达）** | `palette/safe_area/typography/layout` 在 spec 显式，三引擎共读；DNA 不再选引擎。**偏差**：本轮 spec 用实验调色板（沿用上轮成片），字幕底边 10%（192 px）而 DNA 写 120 px；字幕 48 px 对 DNA 47 px → Round 3 对齐 |

## 3. 解耦与正常入口（代码）

| 文件 | 变更 |
|---|---|
| `src/contentops/media/shot_engine.py` | shot spec 新增 `typography / layout / stage / media / data.measurement`（全部可选，旧 spec 兼容）；`resolve_layout()` 四侧安全区独立；`validate_evidence()`（evidence_refs/assets.sha256/data.measurement 三重绑定）；Pillow 适配器画对象关键帧、标尺、到达线、连续进度、状态文字、视频窗/冻结帧、零值显式条形；`build_hyperframes_html()` 同步画上述元素（GSAP 连续 `to`，`<video data-media-start>` 播放窗、`<img class="clip">` 冻结帧、`<div class="clip">` 标签）；`remotion_props()` + `_REMOTION_INDEX_TSX`（React 合成，`calculateMetadata` 从 props 读时长/尺寸，`OffthreadVideo trimBefore`、`Img`、`interpolate`） |
| `scripts/engine_render.py` | 证据校验前置；`MediaSource` 统一解码（冻结 1 帧 / 播放窗按输出 fps 解码，`crop…scale` 到画布矩形，ffmpeg 缺失/字节不足 `MEDIA_DECODE_FAILED`）；3 个渲染器（`pillow-ffmpeg` / `hyperframes` / `remotion-film`）；`--project/--placement-id/--asset-id` 登记；`--compositor` 显式 + `engine_version`；回执新增 `browser/font/evidence/pure_picture/ffprobe` |
| `src/contentops/media/engine_registry.py` | 新增 `remotion-film`（shot-spec 契约，probe 复用 Remotion 4.0.551 探测） |
| `src/contentops/workflow/m5_motion_stage.py` | shot-spec 引擎分支解析项目相对 spec、传登记参数；输出走 `generated_clip` 同一边界 |
| `scripts/production_gates.py`, `scripts/make_content.py` | `motion_choices()` 动态；preflight 对 shot-spec 引擎早失败 |
| `tests/test_engine_registry.py` | 12 项：+ 正常入口三引擎（spec→motion stage→登记→storyboard，断言帧数）、证据错绑阻断、stage/media 渲染+资产哈希阻断；默认 spec 的 `evidence_refs` 改指真实文件 |
| `tests/test_visual_qc_states.py` | Windows 漂移 fixture 修复（`resolve()` 比较 + 断言改写发生） |

验证命令（均在本 worktree 跑过）：

```text
python tests/test_engine_registry.py                    # 12/12（设 CONTENTOPS_HYPERFRAMES_CLI / GSAP / FONT / REMOTION_ROOT / REMOTION_BROWSER 时三引擎正常入口全跑）
python tests/test_m5_motion_integration.py              # 112 passed
python tests/test_animation_backend.py                  # 47 ok
python tests/test_production_gates.py                   # 72 OK
python tests/test_visual_qc_states.py                   # 31 OK
python tests/test_narration_policy_and_pauses.py        # 12/12
python tests/test_m5_authored_motion_boundary.py        # 7/7
python scripts/engine_render.py --list --json           # 注册表探针
python scripts/engine_render.py --engine <E> --spec <shot-spec.json> --out-dir <dir> --output <name>.mp4 --json
python scripts/engine_render.py --compose --clips <pure.mp4> --audio <voice.wav> --out <final.mp4> --json
```

## 4. 引擎调研（Round 2 增量；官方版本与访问日期）

| 引擎 | 官方来源（本轮打开日期） | 本机实际 | 可复用作法 | 本轮实渲 |
|---|---|---|---|---|
| Remotion | 发布页 `https://github.com/remotion-dev/remotion/releases/tag/v4.0.551`（2026-12-31 打开：v4.0.551，12-21；`@remotion/renderer` EPIPE 修复） | `D:/Toolchains/remotion/4.0.551`，remotion/cli 4.0.551；`CONTENTOPS_REMOTION_ROOT` 指向后 `probe.available=true`；Chrome 160.0.8195.44 | `node <cli> render src/index.tsx ShotFilm out.mp4 --props props.json --codec h264 --pixel-format yuv420p --muted --overwrite --browser-executable <chrome> --gl angle`；用 `--props` + `calculateMetadata` 由 spec 决定时长（**坑**：props 不会自动成为 Composition 的 `durationInFrames`，本轮先曾只渲 1 帧，已修并加帧数断言）；输出 `yuvj420p` 需二次 `setparams/scale=in_range=pc:out_range=tv` 归一到 BT.709 tv | **是（两账号）** |
| HyperFrames | `https://github.com/heygen-com/hyperframes`（2026-12-31 打开：Apache-2.0，Puppeteer 无头 Chrome 逐帧 + FFmpeg 编码，Node.js 22.19+） | `0.10.75`（`node …hyperframes.mjs --version`），Node v26.15.0，Chrome 160.0.8195.44 | 根 `data-composition-id/-width/-height/-duration`；`<video data-start data-duration data-media-start muted playsinline>` 播源片窗；`<img class="clip">` 冻结帧（需 PNG 静态文件）；GSAP 单 paused timeline；`tl.to` 连续进度（**坑**：`tl.set` 只在关键帧跳变，本轮修）；同 spec 与 Pillow/Remotion 同版式 | **是（两账号）** |
| Pillow + FFmpeg（现行路线） | Round 1 笔记（Pillow 版本文档、FFmpeg 格式文档，2026-12-31 打开）；本轮复核 `Pillow 12.3.0` / `ffmpeg 8.1.1` | 本机 PATH | 逐帧 PIL → rawvideo 管道 `ffmpeg -vf setparams=bt709…`；`-ss` 精确 seek + `crop…scale` 解冻结帧/播放窗；`ebur128` 与 `fps=5,scale=90:160,format=gray` 做指标 | **是（两账号）** |
| Easel v0.3.0/v0.2.1 | Round 1 笔记（release 页 2026-12-31） | 本 worktree 无 `.runtime`；`resolve_easel --offline` BLOCKED | — | **NOT_RUN** |
| Manim / Motion Canvas / Huashu Art Motion / Huashu Motion | Round 1 笔记 | 探针：Manim venv 缺；Motion Canvas 无无头导出；Huashu Art Motion 1.2.0 仅在共享 skill store 且为项目级 film 契约；Huashu Motion 需手动授权 | — | **NOT_RUN** |

说明：平台创作者实践（YouTube/B站/抖音）本轮**未重新打开**，沿用 Round 1 笔记中的条目（其中多条只注明“搜索摘录，未逐页打开”）；Round 2 新增核对的只有 Remotion v4.0.551 发布页与 HyperFrames 仓库页（上表，2026-12-31）。本轮新增可复用坑：① Remotion 必须用 `calculateMetadata` 从 props 取时长；② Remotion 输出 yuvj420p 需归一；③ HF 连续运动要 `tl.to` 不是 `tl.set`。

## 5. 两个账号的完整候选（≥45 s）

### 5.1 内容与证据

| 账号 | 成片 | 时长 / 帧 | 内容 | 证据绑定 |
|---|---|---|---|---|
| `x-superplay-future-intelligence` | `fifo-film`（单处理位 FIFO 模型） | 47.933 s / 1438 帧 / 18 条字幕 | 同一排队画布：01 处理位、02 等待区；到达到达 1 s 刻线起 5 次对象状态推进（第 1 次接手 4 s、加 2 s 后第 2 次接手 6 s、复算 4 s、复算 6 s、复跑 4 s），下方复算表（`01/用时 4s → 到 1s 接 4s 等 3s`、`02/用时 6s → 到 1s 接 6s 等 5s`）、`python replay_fifo.py`、两条等待条（3 s/5 s）、结论「到达相同 · 等待多 2 秒」、收尾状态「范围：单处理位 FIFO 模型」 | `evidence_refs: project://projects/e2e-fi-fifo-evidence/sources/replay.json`（sha 写入回执）；数值与 `replay_fifo.py`→`replay.json` 一致（`[{arrival:1,start:4,wait:3},{arrival:1,start:6,wait:5}]`） |
| `x-superplay-1024` | `continuity-film`（切构图 vs 固定构图） | 50.700 s / 1521 帧 / 13 条字幕 | 0–17.9 s A/B 双窗同源回放；17.9–38.3 s 单窗逐帧冻结 12 帧（3 个切点 × A/B × 切前/切后，角标帧号）；38.5–41.8 s 再放；42.1–46.8 s 复现第一个切点对；46.8 s 起再放；三行读数表（04.20 s·帧126 → 12.96/4.93；08.33 s·帧250 → 18.76/4.75；12.60 s·帧378 → 15.51/0.00） | `data.measurement` 绑定 `frame-pixel-measurement.json`（crop `[72,365,930,785]`, sample `[228,194]`, 帧 126/250/378）；`assets` 绑定 `source-a-cut.mp4` `1303950d…`、`source-b-flow.mp4` `945785d7…`（=测量记录的两源 SHA）。**非真实录屏** |

旁白：两片均为本机 SAPI 普通话 Kangkang 合成（本地、离线）；旁白文本即字幕文本。`voice.wav` SHA-256：fi `8fac74c6684d1dcf…`，1024 `d29b53e21234025d…`。工程/运行证据：spec 文件在交付目录（`*-shot-spec-2026-12-31.json`），生成脚本 `.scratch/spikes/round2/build_fi.py`、`build_1024.py`。

### 5.2 三引擎渲染与合成（实际引擎 / 版本 / 浏览器 / 字体 / 输入 / 输出 / 耗时）

| 账号 | 引擎 / 版本 | 浏览器 | 字体 | 渲染耗时 | 合成耗时 | 纯画面 SHA-256（前 16） | 合成后 SHA-256（前 16） |
|---|---|---|---|---:|---:|---|---|
| 未来智能 | pillow-ffmpeg / Pillow 12.3.0（ffmpeg 8.1.1） | — | `NotoSansSC-VF.ttf` | 193.4 s | 8.3 s | `bea868737e23eed1` | `ca20ea618b6edd9a` |
| 未来智能 | hyperframes / 0.10.75 | Chrome `160.0.8195.44` | 同上 | 103.6 s | 10.6 s | `67fca48a51f039cd` | `68ecd914160222e9` |
| 未来智能 | remotion-film / 4.0.551 | Chrome `160.0.8195.44` | 同上 | 229.6 s | 11.1 s | `e9966657f074ddbb` | `c2470199cc04fe78` |
| 1024 | pillow-ffmpeg / Pillow 12.3.0 | — | 同上 | 100.1 s | 9.2 s | `e060920c8b503a7c` | `42e5dae72cb8f654` |
| 1024 | hyperframes / 0.10.75 | Chrome `160.0.8195.44` | 同上 | 218.5 s | 9.3 s | `80955de944f6fe8f` | `645d7f5a5ac082c5` |
| 1024 | remotion-film / 4.0.551 | Chrome `160.0.8195.44` | 同上 | 294.5 s | 12.2 s | `ba09e18da55af7ca` | `77f247f5bbc2181d` |

全部 6 条：1080×1920、30/1 fps、H.264/yuv420p、BT.709 三元组 + tv 限幅、AAC 48 kHz 单声道、完整解码退出 0。每条的完整回执（引擎/版本/浏览器/字体/`inputs_sha256`/`evidence`/`output`/`timing`/`command`）在交付目录 `*.receipt.json`；`round2-manifest.json` 同时给出纯画面与合成后 SHA。**失败与返工记录**（均在本轮定位并修复后才出片）：Remotion 先把 `durationInFrames` 落到 1（已修 + 帧数断言）；1024 首版 Pillow 播放窗超出 18.0 s 源片（`MEDIA_DECODE_FAILED`，改为 17.9 s 截止）；1024 首版 B 窗角标被 A 窗/读数框压住、表格键截断（改布局与键）；FI 首版对象关键帧在长空档线性插值导致 01/02 渐隐（加保持帧）；HF 进度条只在关键帧跳变（改 `tl.to` 连续）。

### 5.3 客观指标（同口径，5 fps、90×160 灰度 MAD；`video_eval` 使用已提交 rubric）

| 成片 | 活跃帧比例 | 最长近静止 | 近静止起点 | 平均 MAD | 大幅跳切 | LUFS-I / 真峰 | 解码 PCM SHA（前 16） | `video_eval` |
|---|---:|---:|---:|---:|---:|---|---|---|
| 未来智能 · pillow-ffmpeg | 20.9% | 6.4 s | 3.0 s | 0.224 | 0 | −21.0 / −1.8 dBTP | `ee233efa7e5e5c47` | FAIL |
| 未来智能 · hyperframes | 28.9% | 3.2 s | 37.0 s | 0.355 | 0 | −21.0 / −1.8 | `ee233efa7e5e5c47` | FAIL |
| 未来智能 · remotion-film | 28.9% | 3.2 s | 37.0 s | 0.354 | 0 | −21.0 / −1.8 | `ee233efa7e5e5c47` | FAIL |
| 1024 · pillow-ffmpeg | 30.0% | 3.2 s | 35.0 s | 0.545 | 0 | −21.3 / −1.9 | `eb06b3c544fb97e6` | FAIL |
| 1024 · hyperframes | 30.0% | 3.2 s | 35.0 s | 0.656 | 0 | −21.3 / −1.9 | `eb06b3c544fb97e6` | FAIL |
| 1024 · remotion-film | 30.0% | 3.2 s | 35.0 s | 0.644 | 0 | −21.3 / −1.9 | `eb06b3c544fb97e6` | FAIL |

`video_eval`（同已提交 rubric；各账号 DNA 阈值：未来智能 `max_static_hold_s=2.0`，1024 `=2.5`）：`full_decode/audio_present/duration_range/audio_loudness/color_metadata/fps_target/canvas_target` PASS；`static_hold_limit` **FAIL**（全部 6 条）；`active_frame_ratio`：1024 PASS、未来智能 PARTIAL（建议线 30%，advisory；Audit 2 更正：原写 50%）；`uniform_mechanical_pauses` PARTIAL（SAPI 合成长停顿等距）；`loudness_advisory` PARTIAL。`production_ready=false`、`publish_authorized=false`。

**带声核对（程序化）**：同一账号三引擎合成后解码 PCM 哈希完全相同；字幕 `caption_events` 与 `zh.srt` 由同一 `synthesize()` 的实测起止时间生成（误差 0）；无句尾截断（末字幕到 47.57 s / 50.37 s < 片长）。**主观听审 `NOT_RUN`**（本会话无法接收听觉输入）。

## 6. 同题对拍（3 引擎 × 2 账号，同一 shot spec）

- 控制变量：同一份 `shot-spec-*.json` 交给 3 个引擎（`--engine pillow-ffmpeg|hyperframes|remotion-film`）；同旁白 WAV（PCM 哈希逐字节相同）；同字幕事件（同 SRT）；同字号/布局（`typography`/`layout` 由 spec 决定，三适配器共读 `resolve_layout`）；同 1080×1920/30 fps；同素材 SHA（校验后入回执）；同对象事件与合成条件（`--compose` 同 ffmpeg 8.1.1，192 kbps→160 kbps AAC 单声道）。
- 结果：三引擎输出**版式一致、状态时间线一致**（同一 `resolve_layout`/同一关键帧/同一字幕/同一媒体窗）；1024 三条的活跃/近静止指标完全相同；未来智能的 Pillow 与 HF/Remotion 的差异来自文字渲染粗细（HF/Remotion 变量字重 650–760，Pillow 单一字重），使若干字幕切换的灰度差越过 0.35 阈值（不是内容或时间线差异）。
- 引擎专有差异：单次留存计时（仅作记录、不排序：未来智能 HF 103.6 s / Pillow 193.4 s / Remotion 229.6 s；1024 Pillow 100.1 s / HF 218.5 s / Remotion 294.5 s；Audit 2 更正：原写「HF 最快，Remotion 最慢」）；媒体处理方式；字体权重能力；依赖面（HF/Remotion 需 Node+Chrome；Pillow 需 Pillow+ffmpeg）。**无跨引擎内容差异**。

## 7. 360px 静音观感（目检 360px 帧 + 2×2 拼图；带声主观 NOT_RUN）

| 账号 | 时间点 | 360px 下看到 | 判定 |
|---|---|---|---|
| 未来智能 | 2 s | 01 在处理位、02 在等待区；状态文字「02 第 1 秒到」 | 状态清楚；**小字偏小** |
| 未来智能 | 10 s | 02 在处理位（一次接手后），状态文字「第 4 秒接手」；复算框已出现 | 有可追踪状态推进；表格小字偏小 |
| 未来智能 | 20 s | 01 处理位、02 等待区；「复算：用时 4s → 等 3 秒」；两条等待条 3s/5s | 同上 |
| 未来智能 | 26 s | 同框「复算：用时 6s → 等 5 秒」 | 同上 |
| 未来智能 | 31 s | 场景重置瞬帧（约 1–2 帧两芯片皆隐） | 过渡帧，可接受 |
| 未来智能 | 36 s | 02 等待、01 处理；「第 4 秒接手 → wait = 3」 | 推进清晰 |
| 未来智能 | 42 s | 01 处理位、02 等待区；「输入：到达 1s，用时 4s」 | 同上 |
| 未来智能 | 46 s | 02 在处理位；「范围：单处理位 FIFO 模型」 | 收尾清楚 |
| 1024 | 3 s | A/B 双窗 + 角标；三行读数表；字幕「同一段动画，为什么上面像在翻页？」 | 双窗可辨；窗内细节小字偏小 |
| 1024 | 9 s | A/B 双窗回放（源时码推进） | 同上 |
| 1024 | 17 s | A/B 双窗（源时码推进到「前后帧」句） | 同上 |
| 1024 | 24 s | 单窗冻结帧 `B 固定构图 · 切后 · 第 126 帧` | 采样帧标签清楚；窗内小字小 |
| 1024 | 33–38 s | 冻结帧按帧切换（第 378 帧组） | 帧号可读 |

**已知 360px 问题**：主图「等待区/处理位」、时间刻度（28 px）、复算表格行、`python replay_fifo.py` 等 30–40 px 字号在 360px 宽下约 10–13 CSS px，**静音下不易读**；字幕与主标题可读。**长停留**：未来智能 Pillow 3.0–9.4 s（首轮回放只等不动，6.4 s 近静止）、HF/Remotion 37.0–40.2 s；1024 三引擎 35.0–38.2 s（近静止 3.2 s）。→ 归因：**分镜节拍**（首轮 8 s 只做「到达→等待」，无中间状态）+ **素材**（无真实录屏，窗内是自制动画），不是引擎。

## 8. 测试与门禁

见 §3 命令与结果：`test_engine_registry` 12/12（三引擎正常入口只在设置对应运行时环境变量时执行）、`test_m5_motion_integration` 112、`test_animation_backend` 47、`test_production_gates` 72、`test_visual_qc_states` 31、`test_narration_policy_and_pauses` 12、`test_m5_authored_motion_boundary` 7。`python scripts/dev_check.py`：**ALL CHECKS PASSED 12/12**（2026-12-31，提交前运行；含 repo_policy、repo_secrets、untracked_projects、subprocess_policy、docs_check、i18n、doc_freshness、branch_registry、governance_ledger、test_basic、whitespace；`skill_references` 标 host_specific）。

## 9. NOT_RUN

- 创始人认可的基准片身份（H1）；同引擎**模板消融**；带声**主观**盲评；真机平台 UI/安全区实测；具名 human review。
- **1024 真实授权录屏**（本轮仍是自有诊断动画 `cut/flow`）；项目侧 M5 正式 `script/capture-plan/claims/qc_video` 回执（Round 2 为实验 spec，非正式 project 产出）。
- Easel v0.3.0/v0.2.1、Manim、Motion Canvas、Huashu Art Motion、Huashu Motion 实渲；HyperFrames 生产导入（0.8.222 锁与 0.10.75 实渲的差异仍在）；`m5_pipeline` 端到端 `stage_compose`（Easel 缺失，ADR-023）。
- ~~Windows CI 推送后复跑~~（Audit 2 更正：`9462b15c` 的 Windows、Ubuntu、repo policy 三项 CI 均已通过）；`python scripts/dev_check.py`（提交前在 §11 记录）。
- 跨引擎混剪；任何付费 provider；发布。

## 10. 待创始人拍板

1. 认可的「定时 Codex 成片」文件/SHA/出处（H1）。
2. 1024 的真实操作录屏授权（录什么工具、能展示哪些界面/终端）与两个账号 Round 2 实验题材的授权范围。
3. 是否授权补装 Easel runtime / Remotion 正式依赖（`extensions/animation-remotion/node_modules`）、是否按 ADR-023 决定生产合成器。
4. DNA 字幕边距（120 px）与字号（47 px）是否要逐像素兑现（本轮用 10% 留白、48 px 作为实验值）。

## 11. Round 3 接手点

1. **按实测语音重排节拍**：把两片的长停留（FI 3.0–9.4 s；两片 35–38 s）切短为 ≤ DNA 上限的状态推进（例如首轮等待段加第二观察对象/中间刻度变化）；重跑三引擎并复测 `video_eval`。
2. **同引擎模板消融**（同引擎换版式/字号/节拍），补上 Audit 1 必 4 的“同引擎”一轴；带声主观盲评请人完成。
3. **1024 真实录屏接入**（需拍板 2）：用 `media` 段替换自制动画，保留 A/B 与采样帧流程；同屏/同窗对拍按 `assets` 哈希登记。
4. **DNA 对齐**：把 `safe_area`/`typography` 直接由 `config/accounts/*.json` 导出（120 px、47 px），并在 spec 生成器里读取。
5. **M5 端到端**：`stage_compose` 仍走 Easel（ADR-023）；Easel 缺失时用 `engine_render --compose` 作为实验合成器，正式切换需具名 ADR。
6. 360px 可读性：把 30–36 px 的辅助字号提到 ≥ 44–48 px 或拆行，按 360px 复核。
