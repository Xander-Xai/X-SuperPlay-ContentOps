---
status: fail
canonical: false
issue: "#550"
date: 2026-12-31
---

# #550 Round 2 独立审核

**Round 2 审核不通过。** 受审提交 `9462b15c` 交付了双账号各三条可解码的完整实验候选，Windows CI 已恢复。1024 的灰度差表可以复算，但三种渲染器的若干「切前」画面实际用了切后帧。按交付说明在同一项目只改引擎，M5 在登记时发生资产 ID 碰撞。六条候选均超出账号近静止上限。Round 3 应先修证据与切换契约，再用可比候选做选型。

范围包括[实验设计](2026-12-31-decoupling-experiment-plan.md)、[Round 2 报告](2026-12-31-round2-decoupling-report.md)、[Round 1 审核](2026-12-31-audit-round1.md)、`cdd54309..9462b15c` 的差异和 `<OUTPUT_ROOT>/2026-12-31/550-round2/` 的原件。以下以独立复测为准。静音先做 360px 抽帧目检，再核对成片音轨、响度、停顿和字幕。带声主观整片、静音全帧连播和带声盲评均为 `NOT_RUN`。审核在同一上下文分别做 Spec 与 Standards 两轴，遵循本次单审要求。

## Spec · 成片、证据与实验方法

### 六条成片实测

`ffprobe -v error -count_frames -show_streams -show_format -of json <MP4>` 验证六条均为 1080×1920、30/1 fps、H.264/yuv420p、BT.709 三元组和 tv 限幅、一条 AAC 48 kHz 单声道。未来智能三条均为 47.933 s / 1438 帧，1024 三条均为 50.700 s / 1521 帧。六条均通过 `ffmpeg -v error -xerror -i <MP4> -map 0:v:0 -map 0:a:0 -f null -`，实际 SHA 与清单及合成回执一致。

| 账号 / 引擎 | 成片 SHA-256 前缀 | 活跃度 | 最长近静止（成片时码） | 平均 MAD | 节奏 QC |
|---|---|---:|---|---:|---|
| 未来智能 / Pillow | `ca20ea618b6edd9a` | 50/239 · 20.9% | 6.4 s，03.0–09.4 | 0.2240 | FAIL |
| 未来智能 / HyperFrames | `68ecd914160222e9` | 69/239 · 28.9% | 3.2 s，37.0–40.2 | 0.3546 | FAIL |
| 未来智能 / Remotion | `c2470199cc04fe78` | 69/239 · 28.9% | 3.2 s，37.0–40.2 | 0.3541 | FAIL |
| 1024 / Pillow | `42e5dae72cb8f654` | 76/253 · 30.0% | 3.2 s，35.0–38.2 | 0.5450 | FAIL |
| 1024 / HyperFrames | `645d7f5a5ac082c5` | 76/253 · 30.0% | 3.2 s，35.0–38.2 | 0.6555 | FAIL |
| 1024 / Remotion | `77f247f5bbc2181d` | 76/253 · 30.0% | 3.2 s，35.0–38.2 | 0.6439 | FAIL |

`python scripts/video_eval.py <MP4> --account <slug> --json` 六次均退出 1，rubric 1.0.0，5 fps / 90×160 / 灰度 MAD。硬失败为 `static_hold_limit`，未来智能上限 2.0 s，1024 上限 2.5 s。未来智能的活跃度建议线实为 **30%**，Round 2 §5.3 写成了 50%。§0 所述 2.4 s 也没有出现在这六条的最长近静止中。两条参考与候选画幅不同，比较限于镜头表达。

| 核验项 | 判定 | 独立证据 |
|---|---|---|
| 双账号完整候选 | PASS | 两账号各三条 ≥45 s。完整解码、帧数、画幅、音轨和成片 SHA 的结果见上表。 |
| 同分镜跨引擎的控制变量 | PARTIAL | 两份原始 spec SHA 前缀分别为 `259ee31314e28227`（未来智能）、`c9e69059f9eec9453`（1024）。重算每种引擎的规范化输入哈希均与留存的渲染回执相符。六份纯画面也与清单、纯画面回执相符。每账号三引擎的题旨、素材、旁白、字幕事件、画幅、帧率和 FFmpeg 合成条件一致。实际画面的媒体边框、进度条和字重有差异，尤其是 1024 的 HyperFrames 叠窗，视觉等价未达标。 |
| 音轨、字幕和响度 | PASS（客观） | `ffmpeg -map 0:a:0 -c:a pcm_s16le -f hash -` 得出未来智能 `ee233efa7e5e5c47`、1024 `eb06b3c544fb97e6`，同账号三条分别一致。两组 SRT 与 spec 逐条文本及毫秒时码相同，18/13 条，末条分别结束于 47.571/50.370 s。原 WAV SHA 前缀 `8fac74c6684d1dcf` / `d29b53e21234025d`。响度 −21.0/−21.3 LUFS-I，真峰 −1.8/−1.9 dBTP。近等长停顿分别 18/12 处，时长极差 0.135/0.112 s。 |
| 360px 主观验收 | PARTIAL | 六条按 1 s 抽取 360px 帧并对争议点精抽，时间码复核见下表。带声主观听看和盲评 `NOT_RUN`。PCM 相等只核实控制变量。 |
| 未来智能 FIFO 数值与叙事 | PARTIAL | 独立执行 `python projects/e2e-fi-fifo-evidence/sources/replay_fifo.py` 得到到达 1 s、接手 4/6 s、等待 3/5 s。成片表和等待条兑现。表中「01 / 用时 4s」「02 / 用时 6s」与画布的任务 01/02 共用编号，容易把两组服务时长读成两个请求各自的用时。口播说一号增加 2 s，表格应明确两行是两次实验，等待者始终是 02。 |
| 1024 数值和画面真实性 | FAIL | 数值与两源 SHA 可复算，冻结帧真值仍错绑，见下方复算。视频开头写「自制对照」，结尾明确来源性质。真实操作录屏覆盖为 0%，DNA 的正式试验素材要求见 `real_source_ratio_min_70`。正式项目侧脚本、capture plan、claim 关联及 `qc_video` `NOT_RUN`。 |
| 调研在测试前 | PARTIAL | Round 2 §4 有版本、访问日及最小配方。审核复查 Remotion 发布页、官方 API、HyperFrames 时序说明及 Vibe Motion 的持续对象实践。交付仍缺每个实测引擎的可核验创作者实例和能证明先调研、后测试的记录。Round 2 §4 明载平台实践沿用前轮，含未打开正文的摘录。审核阶段的外部复查无法补齐时序证据。 [Remotion v4.0.551](https://github.com/remotion-dev/remotion/releases/tag/v4.0.551) · [Remotion calculateMetadata](https://www.remotion.dev/docs/calculate-metadata) · [HyperFrames HTML 契约](https://github.com/heygen-com/hyperframes/blob/main/docs/reference/html-schema.mdx) · [Vibe Motion 实践](https://github.com/vibe-motion/remotion-code-motion-explainer/blob/main/SKILL.md) |
| H2、H4、H6 与选型 | PARTIAL | 三个渲染器执行同一版式，且六条都经过同一 FFmpeg 实验合成器。方法能发现适配器差异及共同停留问题。H2 的因果归属仍待同引擎模板消融，H4 拼接链与整片连续链的正式对照 `NOT_RUN`，H6 账号级优胜 `NOT_RUN`。未把运行成功记为优胜，但 §6 的「HF 最快」只适用未来智能的单次留存计时，1024 留存计时 Pillow 100.1 s、HF 218.5 s。Pillow 活跃度差异可能同时受顶部进度图形、字重和时序栅格影响，暂无单因素实证。 |
| H1 创始人基准 | NOT_RUN | 无具名确认的 MP4、SHA 或出处。v4.2 / v5 继续作为历史临时对照。 |

### 360px 时间码复核

以下均用成片时码。灰度差读数旁的 04.20 / 08.33 / 12.60 s 则为 30 fps **源片**时码。抽帧方法为 `ffmpeg -i <MP4> -an -vf fps=1,scale=360:-2 ...` 与 `-ss <time> -i <MP4> -an -vf scale=360:-2 -frames:v 1`。

| 报告时间码 | 判定 | 独立目检 |
|---|---|---|
| 未来智能 02 / 10 / 20 / 26 s | PASS | 02 s 为 02 到达、01 占处理位。10 s 为 02 接手且复算框可见，复算框开场已在画面。20/26 s 分别展示等 3/5 秒，两个对比条均在。处理区与刻度约 9 px，命令和表行争夺注意力，Pillow 的细字尤其难辨。 |
| 未来智能 31 s | PASS | 约 30.97–31.00 s 两个任务块均隐去，31.03 s 后恢复 01。「复跑」仅重置中心对象，主画布保留。 |
| 未来智能 36 / 42 / 46 s | PARTIAL | 36 s 实为 **02 在处理位、01 不在画布**，状态显示「第 4 秒接手 → wait = 3」。42 s 为 01 处理、02 等待，输入提示一致。46 s 为 02 处理，范围限制在**底部字幕**，画布状态已回到「第 4 秒接手 → wait = 3」。 |
| 1024 03 / 09 / 17 / 24 s | PARTIAL | 前三点为双窗，03 s 提问、17 s 铺垫前后帧。24 s 是 B / 切后 / f126。约 17.90 s 转冻结窗后，HF 仍留两条回放框边线，24 s 边框横穿内容。Pillow 和 Remotion 没有这个叠窗问题。 |
| 1024 33–38 s | PARTIAL | 33 s 为 A 切前标签 f377，35 s 为 B 切前标签 f377，38 s 为 B 切后 f378。标签能读，部分冻结像素错绑。HF 的旧窗边线仍在。字幕在约 35 s 已预告再放，实际双窗到 38.50 s 才开始。 |
| 1024 38.5–41.8 / 42.1–46.8 / 46.8 s 起 | PARTIAL | 双窗 38.500–41.820 s。冻结组实际从 42.120 s 起至 46.800 s，42.10 s 仍空场。46.80 s 尚未再放，实际恢复于 47.060 s。HF 在间隙保留空框，Pillow、Remotion 留空。 |

本地抖音参考只读比对。两条均为 1920×1080 / 30 fps / AAC 44.1 kHz 双声道。小白debug vLLM（`7698986937880743211`，SHA 前缀 `b83f1c3e`，787.735 s）在 14–19 s 同场跟住手机、服务器和回包，约 20 s 切到 GPU 队列，22–23 s 用累积请求与秒钟推进。未来智能继承了对象身份和工程范围，证据的揭示顺序仍弱。AI趋势报（`7647863360217713946`，`04244005`，67.245 s）4 s 仍为反例，6 s 已见 GitHub 页面，14 s 取仓库头部，18–23 s 在原页结构与 README 局部间变化，24 s 为效果页。1024 的窗口内缺少可放大核对的真实操作和定位线。这些时间段只做画面拆解。

### 1024 冻结帧复算

从 `projects/e2e-1024-edit-evidence/sources/` 读取两源，`python scripts/video_boundary_compare.py <A> <B> --frame 126 --frame 250 --frame 378 --crop 72 365 930 785 --sample 228 194` 得到 **12.9646/4.9288、18.7637/4.7527、15.5141/0.0000**。源 SHA 与 [测量记录](../../projects/e2e-1024-edit-evidence/sources/frame-pixel-measurement.json) 一致。Round 1 的表格数值错配已修复。Round 2 的冻结路径仍将源帧换算为四舍五入的毫秒，再用输入 `-ss` 取首帧。就本机 FFmpeg 8.1.1 而言，`-ss 4.167` 取 f126，`-ss 12.567` 取 f378。

| 成片窗口（两端按 spec） | 标签 | 独立像素证据 |
|---|---|---|
| 17.900–19.599 / 21.298–22.997 s | A / B 切前 f125 | 两套留存冻结 PNG 都与精确 f126 同裁切、同尺度的 RGB 逐字节一致。Pillow 成片取窗内部，A 在 18.750 s 相对 f125/f126 的 RGB MAD 为 14.788/2.425，B 在 22.148 s 为 5.786/2.487。 |
| 31.493–33.192 / 34.891–36.590 s | A / B 切前 f377 | 两套冻结 PNG 与精确 f378 一致。Pillow 在 32.343 s 的 A 窗相对 f377/f378 为 18.011/2.532。B 的采样差为零，成片无法单凭像素区分，解码取帧实验和 PNG 对照仍可验证所走路径。 |
| 42.120–43.290 / 44.460–45.630 s | 复现 A / B 切前 f125 | 两套冻结 PNG 与 f126 一致。Pillow 在 42.705/45.045 s，两窗均明显更接近 f126。 |

定位方法为 `ffmpeg -ss <ms> -i <source> -frames:v 1 -f hash -` 对比同源 `-vf 'select=eq(n\,<frame>)'`，再对原渲染缓存的 PNG 做同裁切 RGB 比较。第 250 帧组的切前 f249 和切后 f250 用此法均匹配。双窗播放裁切 `[72,490,930,461]` 与测量裁切 `[72,365,930,785]` 有意不同，成片应指出读数来自冻结窗的采样区域。暂无素材或平台成效伪造证据。错误影响观众对切前/切后的判断。

## Standards · 入口契约、测试与治理

| 核验项 | 判定 | 独立证据 |
|---|---|---|
| 账号 DNA 选择与否决引擎 | PASS | 两份视频 DNA 均无 `motion_profile.backend`。`resolve_motion_backend` 在无显式选择时为 unset，项目及 intent 可选，遗留 DNA 只记录。1024/FI 的视觉约束仍存在。重跑 `test_engine_registry.py` 与 `test_m5_motion_integration.py` 覆盖旧 DNA、显式选择和 none。 |
| H3 独立渲染与 M5 新项目 | PASS | 六条成片的原渲染回执及同 spec 哈希校验通过。设定现有本地运行时后，重跑 registry suite，Pillow、HyperFrames 0.10.75、Remotion 4.0.551 各从项目相对 spec 经 motion、登记到 storyboard，均 45 帧。覆盖范围是三个独立的全新项目。 |
| H3 同一项目换引擎 | FAIL | 隔离项目固定 `placement=L1`、`asset_id=motion-a`、spec SHA 前缀 `a123fe758e8604af5`。先选 Pillow 成功到 storyboard，随后只改 `motion.backend` 并刷新 fixture preflight，HyperFrames 和 Remotion 均渲完后报 `ASSET_ID_COLLISION:motion-a`。原源资产指针仍是 Pillow，两套新 manifest 已写入。落点 [generated_clip.py](../../src/contentops/media/generated_clip.py#L194)、[engine_render.py](../../scripts/engine_render.py#L519)。 |
| 显式选择与注册表执行 | FAIL | 动态 choices 能看到新增的已登记 shot-spec 名称，执行仍落进固定三个函数的 `_RENDERERS`，实测 `ENGINE_RENDER_UNSUPPORTED`。M5 的强制重渲白名单也拒绝这三个 shot-spec 后端，auto planner 无后端时仍提供 Huashu 默认值。登记元数据、支持能力和真正调度尚未收敛。 [engine_render.py](../../scripts/engine_render.py#L426) · [m5_motion_stage.py](../../src/contentops/workflow/m5_motion_stage.py#L643) · [motion_planner.py](../../src/contentops/media/motion_planner.py#L728) |
| H5 缺运行时早失败 | PARTIAL | 官方测试的缺 HyperFrames CLI 分支返回 `BLOCKED / RUNTIME_MISSING`。保留 CLI、清空 GSAP 后单独复验，`--probe hyperframes` 仍返回 `available: true`，直接渲染退出 2 / `RUNTIME_MISSING`，无降级。当前 preflight 只依据 registry probe，无法提前识别这个必需依赖。 [production_gates.py](../../scripts/production_gates.py#L674) · [engine_registry.py](../../src/contentops/media/engine_registry.py#L286) |
| 合成器解耦 | FAIL | 实验 CLI 有 `--compositor`，默认 FFmpeg。明确选 Easel 实测退出 2 / `COMPOSITOR_UNAVAILABLE`。生产 M5 仍固定调用 Easel，离线解析冻结 runtime 为 `BLOCKED / no Easel runtime found`。生产端到端和冻结引擎实渲 `NOT_RUN`。 [m5_pipeline.py](../../src/contentops/workflow/m5_pipeline.py#L479) · [ADR-023](../../docs/adr/ADR-023-compositor-policy.md) |
| 证据校验未封闭 | FAIL | 对交付 spec 分别交换 A/B 资产路径及与之匹配的 SHA、只改屏显表格值、挪冻结时间、改冻结裁切，四个审核 fixture 经 `validate_shot_spec`、`validate_evidence` 均被接受。函数把测量 JSON 的两源 SHA 写进回执，未和实际 A/B 资产交叉比对。画面文字和冻结窗也各有独立字段。当前成功证明只涵盖所声明字段的局部一致。 [shot_engine.py](../../src/contentops/media/shot_engine.py#L377) |
| H7 DNA 的视觉约束 | PARTIAL | 两 spec 实用字幕字号 48 px、底边 10%（192 px）、侧边 6%，DNA 字号 47 px、字幕垂直边距 120 px、侧边 7%。四侧可独立表达的布局合同已加，完整 DNA 导出、像素一致性及平台真机 `NOT_RUN`。 [未来智能 DNA](../../config/accounts/x-superplay-future-intelligence.json) · [1024 DNA](../../config/accounts/x-superplay-1024.json) |
| 测试及 Windows CI | PARTIAL | 定向复跑 registry 12、M5 motion 112、animation backend 47、production gates 72、visual QC 31、narration 12、authored motion 7，均退出 0。基于 `9462b15c` 的 Windows、Ubuntu、repo policy 均通过，Round 2 的「Windows CI 待跑」已过时。现有「同项目同 spec」测试在循环内重建路径和资产清单，并把引擎名写进 `shot_id`，缺实际切换、注册到执行、失败后清单一致性及精确帧回归。E10 现有回退的本地保留 patch SHA 前缀 `bd41ea56dd8cd9cc` 核对吻合，六次 QC 使用已提交 rubric。 [测试用例](../../tests/test_engine_registry.py#L279) · [CI 运行](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/52842104534) |
| 分支、PR、main | PASS | 复核时 PR #559 头为 `9462b15c`，分支 `feat/550-round2-material`，保持 Draft，底为 #551 分支，标题与正文引用 #550。远端 main 为 `f229bd4b`，`git merge-base --is-ancestor 9462b15c origin/main` 退出 1。分支登记 PR 559，复核日 2027-01-13。 [Draft PR #559](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/559) |
| 人审、发布及付费 | PASS（所见回执及执行范围） | 六份合成回执均为 `human_review: NOT_RUN`、`production_ready: false`、`publish_authorized: false`、`execution_authorized: false`。本地配音脚本使用 SAPI，渲染回执指向本地 renderer/FFmpeg。审核未调用付费 provider、签人审或执行发布。历史全机网络和账单审计 `NOT_RUN`。 |

## 必须修（阻断下一轮）

以下五项为 Round 3 入场修复与出轮验收项。

1. **修 1024 证据帧并绑定屏显。** 在 `shot_engine.py` 明确表达源帧号、A/B 资产、裁切和采样，屏显标签与表行从已验证记录生成。在 `engine_render.py` 的 `MediaSource` 按精确帧号解码。回执同绑源 SHA、实际帧号/PTS、冻结图 SHA 和数值。补 f125/126、f249/250、f377/378 像素回归，覆盖交换 A/B、改屏显数值、错帧和错裁切。
2. **贯通同项目切换，再谈可插拔。** 在 `generated_clip.py`、`engine_render.py` 和 `m5_motion_stage.py` 定义同一已生成资产重渲时的安全替换及失败回滚，确保原指针、重复写入和跨后端 manifest 一致。让注册表同时描述可执行入口和必要依赖，`production_gates.py` 在渲染前拒绝缺适配器或 GSAP 等依赖。用同一项目、同一字节 spec、相同 placement/asset ID 依次跑至少两引擎到 storyboard。生产合成能力由 ADR-023 决策后另验。
3. **消除适配器的画面差异后再重做受控对拍。** 修 `shot_engine.py` 中 HyperFrames 播放窗容器的显隐与 Remotion 播放窗边框。固定字号和字重，回归 17.900 s、24 s、35 s、42.100 s、46.800 s 边界帧。Round 3 记录官方版本、已打开的创作者实例和调研先后，再分别做同分镜跨引擎、同引擎单变量版式/节拍消融与连续/拼接对照。按随机顺序做 360px 静音及带声逐段盲评，留具名回执。
4. **重排双账号候选节拍并复跑 QC。** 从两份 shot spec 和实测旁白时间线修起。未来智能优先处理 03.0–09.4、37.0–40.2 s，拆开案例编号和请求编号，让工程输入、接手、等待和输出按顺序出现。1024 优先处理 35.0–38.2 s，将预告、真实动作及放大采样窗对齐，压掉轮空间隙。用 2.0/2.5 s 现行门槛复跑 `video_eval`，成片摘要绑定最终 SHA 和 rubric。
5. **让 1024 的最终候选具备真实来源。** 素材范围获批后，把真实操作录屏及同窗 A/B 录入 `script/capture-plan.json`、`sources/assets.json` 和 claim 关联，提供采样帧、授权范围及项目侧 `qc_video` 回执。未来智能同步补全项目侧输入与 claim。真实素材尚未获批时，本轮诊断动画保留为内部对照。

## 建议修

- 修正 Round 2 §0、§5–§7 和 PR 摘要的时间点、活跃度建议线、单账号渲染速度和 Windows CI 状态。统一用「源片时码」「成片时码」「5 fps 检出起点」，稳定复跑至少两次才比较耗时。
- 在本地交付清单同时索引最终 MP4、纯画面、原渲染回执、WAV/SRT 和脚本输入。现有 `*.receipt.json` 是合成回执，纯画面及其渲染回执在过程目录。补统一的 spec-only 哈希、rubric 哈希和完整命令索引，便于跨机器复核。
- 360px 先验证最密一屏，优先放大读数及身份标记。未来智能以工程状态作焦点，1024 把可辨源窗与读数相邻放置。DNA 导出应明确字幕 47 px / 垂直 120 px / 两侧 7% 和平台安全区的各自用途。

## 保持待定

- 创始人基准、H2 因果归属、H4 生产连续/拼接比较、H6 账号最佳引擎、主链与退役决定，等待控制实验和具名验收。
- Easel 两版本、Manim、Motion Canvas、Huashu 系列实渲，HyperFrames 0.10.75 与 0.8.222 生产导入锁兼容性，正式 M5 端到端、平台真机与具名人审均为 `NOT_RUN`。

## 待用户拍板

1. 指认认可的「定时 Codex 成片」文件、SHA 或能绑定该文件的出处。
2. 确认两个账号的题材和可公开证据边界，尤其是 1024 录什么工具、可展示哪些界面与终端、可使用什么旁白。
3. 确认是否授权补装其余候选运行时。生产合成器的采用另按 ADR-023 具名决策。
4. 确认正式输出是否按 DNA 原值逐像素验收，以及谁负责具名带声审核。

关闭本次审核时，#550 保持开放，具体处置为 Round 2 审核已交付、生产验收继续待办。#559 保持 Draft。下一项是 Round 3 证据帧及 M5 切换修正。审核脚本、联系表和诊断回执保留在治理临时目录，M5 合成 fixture 留在本 worktree 的 gitignored spike。保留供复核的诊断文件和既有 stash，清理待审批。
