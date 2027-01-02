---

translation_of: docs/QUALITY-STANDARD.md
language: zh-CN
translation_status: synced
---

# 质量标准

[English](QUALITY-STANDARD.md) | [简体中文](QUALITY-STANDARD.zh-CN.md)

> Last verified: 2027-01-03. `custom_scene` 归入 `NON_REAL_SOURCE_KINDS`（`evidence_capable=false`），并在缺少 `scene_file`、路径越界、外链、`<script` 与非确定性循环时失败关闭；`1920×1080` 视觉 QC 按 `320:180` 采样（Spec #596、T1 #597）。
> Last verified: 2027-01-02. 用 `derivation` 场景的 `overlay_props.retain_steps: true` 比较两个结果时，提供两条非空步骤。检查共享标签、分行显示、停留时间与数据源一致性（#556）。
> 最后验证：2027-01-01，分支 `feat/unified-video-master-chain`（ADR-031，Spec #582；T4 #586 / T5 #587）：统一 HyperFrames 0.10.84 v2 主链是唯一整片路线（M5/Easel/V1/证据包链路已在 #587 删除）；最终 `subtitle_burned_or_track` 证据为绑定当前 MP4 精确字节的原生 captions-track 证明 `hyperframes_captions_track/v1` 与参考 sidecar `assets/captions/default.srt`；H3 数字人书挡退役（`AVATAR_BOOKENDS_RETIRED`）；`production_ready=false` 与具名人审不变。
> Last verified: 2027-01-01，分支 `feat/video-chain-v2-consolidation`（ADR-030，Issue #579）：M5 视觉门改为由 `visual_gate.evaluate_visual_report` 评估仓内 `qc_visual.py` 抽帧/黑帧/镜头采样结果（不再要求 Huashu `film_gate.py` 运行时）；`production_ready=false` 与具名人审不变；v2 主链保持 ADR-029 响度/容器/节奏门禁。
> Last verified:2027-01-01，分支 `feat/574-master-chain-capability`（Spec #574，ADR-029；Refs #550 #556 #561 #251）：新增 `config/media/video-master-chain.json` 与 `master_chain_profile.py`（回执绑定 `master_chain_profile_sha256`、`OFF_MAIN_CHAIN_ENGINE` 守卫、与 `hyperframes_runtime.VERSION` 及 npm `package.json` 双重销钉校验）；`hf_scene_templates.py` 新增 `formula_reveal`/`derivation`（Manim 配方语义、共享锚点不动、非重叠顺序交接），采用 HyperFrames 官方三平台交集安全区与 Pillow `getbbox`+中文 1.0em 下限量测且全模板兑现 `font_size_px`；`plan_scenes` 支持导演镜头运动（连续推近 ≤2 次）、可选 `caption_track` 词锚点（`timing_source=word-anchor`）与按镜头作用域的 `highlight_terms` 字幕高亮（并修复 W2 `visibility:hidden` 字幕不可见 bug）；`master_chain_qc.py` 实现两遍 `linear=true` loudnorm + 权威 ebur128 实测复验（`measure_audio`，−14±1 LUFS、TP ≤ −1.5 dBTP 精确上限）、`yuv420p`/BT.709/`+faststart`（`moov<mdat`）硬门，在原子晋升前的同一 staging 文件上执行前后两次全解码与时长校验；视觉节奏指标为 `source: suggested`、`hard_gate: false`，未达标记 `ADVISORY_FAIL` 且绝不置 `production_ready=true`。 本机零付费 15.1s 五类镜头真实渲染冒烟通过（`hyperframes check` `state=OK`、七域 0 error；ebur128 −19.9→−14.0 LUFS、TP −1.8 dBTP；`moov=32<mdat=17140`；SHA 匹配；抽帧证实字幕可见），详见 `research/v2-master-chain-capability-smoke-2027-01-01.md` 与 ADR-029。legacy M5/`make_content.py run` 切流已由 ADR-031 取代并在 #587 删除；30s+ 双账号正式实跑与人审仍为 `NOT_RUN`。
> Last verified: 2026-12-31（Founder 2026-12-31 指令：Q7 规则来源纠偏——70% 真实素材比例与 3–8 秒画面变化属编辑启发式而非平台官方硬规则；主链统一 HyperFrames 0.10.84 + MiniMax 订阅 `asr-1.0` ASR；新增官方 AI 标识合规规则。本条文档修订不改变既有代码测试基线，整片实测验收另行记录。）
> Last verified: 2026-12-30（`3802ab6b`：Owner 将 `x-superplay-future-intelligence` 的手动录屏从 `FORBIDDEN` 放开为 `ALLOWED_CROPPED`；`EXPLANATORY` 模式可选包含裁切后的 `screen_recording_evidence`，仍不强制 70% 实拍占比。）
> Last verified: 2026-12-29（PR #501 Manim 时序保真与失败关闭校验加固；质量标准未变；真实 Manim/LaTeX 渲染为 NOT_RUN。）
> Last verified: 2026-12-28（PR #491 预览回执与数字人 opt-out 边界加固；质量标准未变。）
> Last verified: 2026-12-27 — 整合 Draft 在同一实测字幕时钟与作者合成默认 lane 上记录读速/字宽估计，读取时重算并核默认 SRT 指纹；旧双语回执需重建。长句作为可读性复审建议，不删原义、缩字冒充单物理行通过；完整双语独立轨和摘要角色、当前成片身份、片头尾时钟仍分别核。已知仅预览的同字节正式分发须当前具名权利复审，即使可展示也不能替代实际观察作 proof。均属离线契约/回读，不代替真人听审、实际手机平台和公开发布。
> 最后验证：2026-12-28（同步 Remotion 4.0.551 销钉 #480；质量标准未变。）
> 最后验证：2026-12-27。正式质检 PASS 绑定所选文件的实际字节。可解码、真实显示画幅符合要求，仅是技术检查，不代替镜头与听审、真人审核或平台验收。
> 最后验证：2026-12-27 — 与受保护的 `main` @ `118ab6a2` 同步：固定 v0.3 原生尾段混音在闪避前精确验证解码原生覆盖，仅在 ffmpeg 侧链压缩 EOF 时容忍至多一帧且不补静音；原生底轨偏短仍失败关闭（#377/#438）。
> 最后验证：2026-12-27（基于 #376 的草稿 PR #377，Refs #294）。固定 v0.3 适配器在已渲染的原生底轨之上本地混入声明的旁白、音乐与音效；只给侧链键补静音，原生底轨本身偏短时直接拒绝。
> 最后验证：2026-12-27（Issue #319/#442）——质量标准未降低；合成/M5/打包写入改为事务锁与崩溃恢复，失败恢复旧规范成片/回执；后处理失败阻断审核晋级，成功替换使旧字节绑定 QC/人审失效。仅离线测试。
> 最后验证：2026-12-27（Issue #256 AC2–AC4 运行时安全，基于 `main` @ `84d788a5`）。评分项不变；当必需视觉 QC 运行时（`qc_visual.py`、带 `film_gate.py` 的已声明版本 Huashu 安装）或 Easel 运行时缺失时，M5 在合成前于预检阶段失败关闭。仅合成夹具。
> 最后验证：2026-12-27（PR #443 主线同步：`main` @ `d631ab4e` 已含 #441 ASR 外发/成本授权与 #442 合成锁/恢复，并保留 #424 图文视觉证据复切）。仅离线验证，真实平台交付仍为 `NOT_RUN`。
> 最后验证：2026-12-26（草稿 PR #376，Refs #294）。只对声明循环音乐的成片加门，不要求每条视频必须有声音。
> 最后验证：2026-12-26（fix/306-qc-artifact-binding-governed，基于受保护的 main @ 2f5d5987；Issue #306）。技术 QC 回执绑定实测视频 SHA-256：字节未变才保持有效，同路径替换或旧版仅路径回执视为过期，可变输入或 QC 进程失败不能把旧 PASS 升级，重新对当前字节执行 QC 可恢复有效性。人工审核与发布门禁保持关闭；assembler 原子化留在独立任务（#319）。
> 最后验证：2026-12-26（#311 离线候选）。强制重渲以本次制品字节和具名镜头收据为准；命中缓存或退出却没有新输出不算通过，也不代替真人/真实引擎验收。
> 最后验证：2026-12-26——未新增评分项；MiniMax 生图质检改为按请求画布宽高比检查（不再固定 9:16，横版封面不再被误拒）；Windows 下绕过 `mmx.cmd` 直接调用 Node 入口，避免 prompt 被 cmd.exe 截断。
> 最后验证：2026-12-26（#320 离线 ASR 边界，基于 `main` @ `2f5d5987`）。不新增评分项：旁白检测器不可用不等于取得证据，检测器也不能替代成片人工听审或批准成片。
> 最后验证：2026-12-26（#294 草稿 #375，基于 `main` @ `224c2066`）。正式视频 QC 与素材验证共用一套解码画轨覆盖校验：末帧必须在 0.12 秒容差内覆盖显示画轨首尾并排除挂载封面；时间线无法验证时失败关闭，正式 QC 在旧版控制台也会以 UTF-8 写出 JSON 报告。
> 最后验证：2026-12-19——当前技术质检回执绑定实际受检视频 SHA-256。同名重渲或仅有文件名的历史回执须重验；不代替人工审核。
> 最后验证：2026-12-13——未新增评分项；失败或未知的付费请求不能被静默重建，成功状态只有在产物已持久化（原生 T2A）或任务引用完好（H3）时才会记录。
> 最后验证：2026-12-12（整合分支）——未新增质量评分项；三项硬门行为收紧：被人审拒绝的派生素材在 derived 短路前判为 `REJECTED`；媒体类型按文件核验（图片嗅探 / ffprobe），错标文件不能通过；每个证据 beat 写自己的回执。
> 最后验证：2026-12-11（P0 安全分支）——未新增质量评分项；防重复计费（P0-07）与仅消费 approved Bundle（V7）属于硬性生产门，不进入评分。
> 最后验证：2026-12-09，#215 已验收：Future Intelligence 单片 30–300 秒，实测 300 秒硬上限。
> 最后复核：2026-11-17，对照 `scripts/qc_video.py`、`scripts/qc_visual.py`
> 与 `src/contentops/media/` 的媒体 QC 归一化逻辑。

> 视频和内容质量门控。无凭证 = 任务未完成。

## 视频质量门控

| 门控 | 要求 |
|---|---|
| 分辨率 | ≥1080p |
| 帧率 | ≥30fps |
| 音频 | 48kHz / 立体声 |
| 时长 | ≤5min（短视频标准） |
| 字幕 | 正确显示，无遮挡 |

### 画轨首尾覆盖
正式 QC 与素材验证共用一项硬门：读取实际显示流的解码帧时间戳与末帧持续时间，排除专辑或挂载封面，按流时间基比较成片首尾。超出 0.12 秒容差的无画面片头或片尾为失败；容差只用于常见捆绑/解码取整，不是允许任意加音轨。VFR 与有真实时值的持帧可以通过此项；画面审美、停滞、字幕、音色以及作者接受仍由原检查决定。末帧时值缺失时，只承认其 PTS；时间线无法验证时不得声称通过。

### 循环 BGM 的音轨覆盖
固定 Easel 合成器的循环 BGM 跨度检查与本地压低/混音适配器已随 `assemble_easel.py` 在 #587 删除（ADR-031）。统一 HyperFrames v2 主链在单一时间线内混合旁白、原生音频与已声明 BGM，并在晋升前对精确 staging MP4 执行交付硬门：两遍 loudnorm + 权威 ebur128 复验（−14±1 LUFS、TP ≤ −1.5 dBTP）、`yuv420p`/BT.709/`+faststart`、全解码与时长校验（`master_chain_qc.py`，ADR-029）。混音通过不等于听辨出背景音乐，更不等于响度、风格或真人通过；可听内容与响度判断仍需人审。

### 成片字幕证据
v2 主链把字幕保留在原生 HyperFrames captions 轨（`hyperframes_captions_track/v1`），并写出参考 sidecar `assets/captions/default.srt` 供平台软字幕上传/留档。最终 QC 只在原生 captions-track 证明 sidecar 同时绑定当前 MP4 精确字节、合成目录摘要、`caption-track.json` 摘要、cue 数量与合成 HTML 字幕轨（`data-track-kind="captions"` 且每个 cue 对应一个 `caption-cue-` 元素）时接受它。版本绑定的历史 Easel 烧录证据仅对历史项目有效；亮底带、其他字幕轨、旧收据或不匹配的 sidecar 均不能通过。缺少 `receipts/narration.json` 的历史或非 M5 分镜仍保持 `voice_not_silence` 通过并标注 `PROVENANCE_UNVERIFIED`；回执存在但损坏、缺源或 SHA 不匹配仍失败关闭。这些发现不替代对可读性与口播同步的人审。

## 仅用于测试的视频时长策略

**本策略只约束开发、研究、冒烟与回归用的视频请求，对生产镜头时长没有任何约束力。**
生产镜头由叙事与北极星决定，不由本规则决定。

视频是 MiniMax M Plan Explore 订阅中最贵的模态：一次 4 秒 768P 的 H3 任务消耗了
**周窗口的 7 个百分点**，而视频只计入周窗口。因此一次随意的 10 秒"快速检查"，
成本会高于最短的合法检查。

```yaml
TEST_VIDEO_DURATION_POLICY:
  preferred_seconds: [1, 3]
  effective_duration:
    if provider_min <= 3: 1-3 秒区间内最短的受支持时长
    else:                 provider_min
  never: 绝不因为"更便宜"就发送不被支持的 1 秒 / 2 秒 / 3 秒请求
  longer_than_minimum_requires:
    - test_objective
    - why_minimum_is_insufficient
    - quota_budget
  production_duration: NOT_CONSTRAINED_BY_THIS_POLICY
```

已核验的输出时长范围，2026-10-04 对照当前公开 API schema、官方 CLI 帮助与 M2.0
真实回执复核：

| 模型 | 范围 | 类型 | 有效测试时长 |
|---|---|---|---|
| `MiniMax-H3` | 4-15 | 整数枚举 | **4 秒** |
| `MiniMax-H3-Max` | 5-15 | 整数枚举 | **5 秒** |

分辨率不改变该范围（H3 的 `768P` 与 `2K` 都接受 4-15）。参考**输入**素材是另一条
约束：每段 2-15 秒，合计不超过 15 秒。

实现与测试：`src/contentops/media/test_duration_policy.py`，由
`tests/test_minimax_speech.py` 覆盖。CI 不发起任何 provider 请求。

> "测试用 4 秒"指的是该 provider **最短的合法测试时长**，
> **不表示**生产视频只能有 4 秒。

## 证据优先原则

所有声明必须可追溯到真实执行凭证。无凭证 = 声明无效。

成片用 `real_source_duration_ratio` 测量真实素材的**可见秒数**（`qc_video.py`）：
重叠区间只计一次；图解、标题卡、生成画面与动效子片不计，缺来源/权利/时段记录仍 `BLOCKED`。
**比例下限按策略解析，不是平台官方统一硬比例**（2026-12-31 核实：YouTube 与 TikTok 均无 70% 规定；
`QUALITY-STANDARD` 旧的“3–8 秒必须视觉变化”同属编辑启发式而非平台官方规则）：

- `qc_video._real_source_floor(project)` 按 `project.yaml` `content_type` 与账号 DNA
  `evidence.mode` 解析：实证/录屏类题材或 DNA `EVIDENCE_LED`（如 1024 直接实证题材）保持
  **0.70 下限，低于即 FAIL**；
- 讲解类 `content_type` 或 `EXPLANATORY` / `CLAIM_LED` 模式 → `0.0` 实拍下限（不把动画冒充录屏），
  但来源分类、claim 证据引用和权利许可仍强制检查，缺失/冲突即 `BLOCKED`；
- 视觉节奏按“景别/构图递进 + 账号 DNA `dna.retention.max_static_hold_s` 最大静止时长”控制与抽帧复审，不做机械秒表硬切；
- 生成画面永不承担实证角色（`evidence_capable=false`），`source_type` 与 `source` 溯源必填。

## 配音与 ASR 验证边界

- 生产 ASR 统一走 **MiniMax 订阅 `asr-1.0`**（`verbose_json` + `timestamp_level=word` 取字/词时间戳，
  用于字幕对齐与读音回检）；生产 TTS 走 MiniMax 订阅合成，生产链路不用本地离线 ASR 模型。
- 在线音频外发仍需具名签名项目策略（`receipts/asr-egress-authorization.json` / `scripts/asr_authorize.py`），
  按实际旁白字节 `audio_sha256` 派生单次 grant 并受 `cost_scope` 与有效期约束；无授权仍失败关闭。
- ASR 只是**检测器**，永不替代人工听审，也不改 `production_ready`。

## 平台合规与 AI 生成内容标识（官方一手核验，2026-12-31）

- **中国《人工智能生成合成内容标识办法》**（2025-09-01 施行，[网信办全文](https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm)）：
  视频起始画面与播放周边显式提示（第四条）、元数据隐式标识（第五条）、平台核验与补标（第六条）、
  用户发布主动声明且不得恶意删除/篡改/伪造/隐匿标识（第十条）→ 交付包必须含 AI 内容清单与具名确认，
  转码/导出链不得为隐藏 AIGC 标识而剥离元数据。
- **YouTube**：[AI 内容披露](https://support.google.com/youtube/answer/14328491)、
  [2026-05 自动标注](https://blog.youtube/news-and-events/improving-ai-labels-viewers-creators/)、
  [inauthentic/reused 政策](https://support.google.com/youtube/answer/1311392)（2025-07-15 改名，限制模板化批量、
  不可区分的 AI 批量内容）与 [Shorts 格式](https://support.google.com/youtube/answer/12779649)（方形或竖屏且 ≤3 分钟）。
- **TikTok**：[社区诚信与真实性准则](https://www.tiktok.com/community-guidelines/en/integrity-authenticity)
  （逼真 AI 内容需标注，无新增加工的非原创/重复素材不进 For You 分发）。
- 披露清单由 `src/contentops/media/aigc_disclosure.py` 离线生成（`tests/test_aigc_disclosure.py` 覆盖），
  平台声明开关与发布始终由人手动执行（`MANUAL_ONLY`，`production_ready` 只有具名人审能改）。

## 人工审查门控

发布前必须有人工审查。自动化检查通过 ≠ 可发布。

## 生成图片质量（M3，Issue #20）

生成图片可以支持视频，但绝不能作为证据。

| 要求 | 规则 | 实现位置 |
|---|---|---|
| 容器已知 | PNG、JPEG 或 WEBP，仅根据魔数字判定 | `image_container.py` |
| 请求与实际均记录 | `requested_extension` 与 `detected_container` | `minimax_image.py` |
| 保留 provider 原始字节 | 只改名，绝不转码 | `minimax_image.py` |
| 尺寸合法 | `[512, 2048]`、8 的倍数，本地校验 | `image_fingerprint.py` |
| 计费可证 | 订阅、四项付费余额均为零、5 小时与周度均大于零 | `billing_guard.py` |
| 凭据绑定 | 门禁与子进程使用同一密钥 | `credentials.py` |
| 可解码且非均匀 | 亮度标准差与极差下限 | `image_qc.py` |
| 容异比 | 允许误差，不要求完全相等 | `image_qc.py` |
| 不得作为证据 | 生成资产拒绝所有事实引用角色 | `image_contract.py` |

**技术 QC 绝不对美术做肯定。** `approved` 只表示“技术上可用”，不表示美观、符合品牌或可发布。那些是人类判断；
一个能报出“可发布”的自动门禁，会训练流程去相信自己。

**空白或近乎均匀的图片不通过。** 纯色填充能正常解码，在所有天真检查眼前跟真图一样，
因此改用像素统计捕获，而不是依赖文件读不出来。

**不向模型索取关键文字。** 若询问“一张基准比较图”，模型会凭空绘制，
而假造的字形会被当成数据阅读。关键文字由后续的确定性叠加层生成。
`text_contamination_suspected` 是基于边缘密度的“可能含文字”信号，而非定论。

### 硬性失败：仅装饰用资产被当作证据

可承载事实的类型，且仅限于这三种：

| 类型 | |
|---|---|
| `REAL` | 真实录制、照片或采集 |
| `SCREENSHOT` | 真实屏幕截图 |
| `SCREEN_RECORDING` | 真实屏幕录制 |

仅装饰用的类型：

| 类型 | 可以 | 绝不可以 |
|---|---|---|
| `DIAGRAM` | 解释架构、流程、关系、概念、序列 | 作为基准、测试结果、分析指标、客户结果、UI 状态、源码事实或生产行为的证人 |
| `GENERATED_IMAGE` | 引子、封面、概念、软试、背景、过渡 | 承载任何事实声称 |
| `GENERATED_VIDEO` | 引子、主视觉、概念、过渡、难以实拍的镜头 | 承载任何事实声称 |

图表是合法且有用的资产。它负责**解释**，而不负责**证明**。
当图表用于说明某个声称时，其后的真实来源必须通过 `claim_refs` 单独可追溯。

将上述任一类登记为 `EVIDENCE`、`CLAIM_SOURCE`、`BENCHMARK_PROOF`、`TEST_RESULT`、
`ANALYTICS_PROOF`、`UI_SCREENSHOT`、`CUSTOMER_PROOF` 或 `SOURCE_CODE_PROOF`，会抛出
`GeneratedAssetEvidenceError`，**即使调用方传入 `evidence_capable=True` 也一样**。
生成资产还要求 `evidence_capable=False` 与 `receipt_ref`。

能力只能下调，不能上调：

```
调用方可以降低能力
调用方绝不能提升能力
```

“是否生成”是**内在溯源属性**，由 `kind` 推导，绝不允许覆盖：

| 内在（由 `kind` 推导） | | 用法（调用方，有边界） | |
|---|---|---|---|
| `generated` | **绝不允许覆盖** | `evidence_use` | 可覆盖 |
| | | `evidence_capable` | **仅能下调** |

```
生成性由 kind 推导，不可被覆盖
调用方可以降低能力
调用方绝不能提升能力
```

`GENERATED_IMAGE` 与 `GENERATED_VIDEO` 始终是生成的；`REAL`、`SCREENSHOT`、
`SCREEN_RECORDING` 与 `DIAGRAM` 始终不是。调用方传入冲突值时**拒绝而非静默归一**，
因为冲突意味着调用方逻辑有误、迁移有误，或有人想绕过溯源。

能力与溯源互相独立。真实材料仅作装饰使用是合法的；
把图表提升为证明不是；把真实材料标成模型生成同样不是。

这是在资产进入系统的唯一入口处抛出的领域错误，而不是一条可被提示词忽略的文档说明。
## 收敛的资产门禁（M4.5，Issue #27）

所有模态共用一套词汇，使合成与最终 QC 可以提出同一个问题并得到一个答案。

| 状态 | 含义 |
|------|------|
| `BLOCKED` | 校验或技术 QC 失败 |
| `DEGRADED_FALLBACK` | 技术上正常；使用了已声明的替代品 |
| `PENDING_HUMAN_REVIEW` | 技术上正常；等待人来判断 |
| `PRODUCTION_READY` | 技术上正常**且**有人已批准 |
| `REJECTED` | 人已查看并拒绝 |

### 技术 PASS 不等于批准

这是关于不同事物的两类论断。一个文件可以完美解码，却仍然是没人愿意发布的镜头；
它也可以很美，同时对自己的尺寸描述是错的。把两者混同，正是流水线相信自己已过关的
途径。

两条规则强制这种分离，且都有测试覆盖：

- 门禁在没有**记录在案**的人工决定时，无法到达 `PRODUCTION_READY`
- **校验器**会拒绝一边声明 `production_ready: true`、一边 `human_review` 仍是
  `PENDING_FOUNDER_REVIEW` 的回执

没有任何自动检查会合成创始人评分，也没有任何检查会从质量推断出批准。生成的图像、
生成的视频与图表另外被标记为 `never_evidence_capable`，因此即使有人要求，它们也
无法承载论断。

### 回退是可见的，且永不自证批准

已声明的回退会说明**请求**了什么、**实际**用了什么、以及**原因**，并设置
`degraded: true`。未命名的替代品在校验阶段即被拒绝。回退会到达
`DEGRADED_FALLBACK`，可用于合成，但绝不会自行变为生产就绪。

### 门禁状态不等于 registry 状态

门禁决定一个资产是否被**合成**接纳；registry 记录**这个资产是什么**。二者必须
一致——registry 中为 `BUILDING` 与 `PENDING_HUMAN_REVIEW`，而门禁为 `BLOCKED`，
就意味着合成与来源证明对同一个文件存在分歧。

#215：Future Intelligence 按单片选择 30–300 秒，默认策划目标 90 秒，实测超过 300 秒硬 FAIL；其他账号及禁止手动录屏、证据审核和发布边界不变。旧回执不追溯改写。

本轮补强：视觉抽样保持真实画幅并要求逐镜头早/中/晚的有效证据；SRT 优先可读单行，过长保留合理换行，既有回执提供预估阅读压力。单行、时码、抽帧均不能代替实际手机端图像、读音、音画匹配和真人审核。

## v2 主链交付与节奏门禁（ADR-029，2027-01-01 新增）

对 `src/contentops/workflow/video_v2_compose.py`（`scripts/render_video_v2.py`）产出的成片：

- **交付硬门（全部 PASS 才允许改动 `final/`）：** 两遍 `linear=true` loudnorm 重编码后，必须用权威 ebur128 测量器（`contentops.media.audio.measure_audio`）实测集成响度在 `−14 ± 1.0 LUFS` 内、真峰值 `≤ −1.5 dBTP`（精确上限，滤波目标 `TP=−1.9` 预留 AAC 编码余量）；`h264`（`libx264`）/`yuv420p`；BT.709 三参（`color_space`/`color_primaries`/`color_transfer`）；AAC 48 kHz；通过解析 MP4 box 证明 `moov < mdat` 的 `+faststart`；在即将原子改名进 `final/` 的同一 staging 文件上做归一前后两次全流解码与时长容差（`0.5 s`）检查；晋升前二次核对 `master_chain_profile_sha256`。任一失败保留旧 `final/` 字节并写 `receipts/compose-v2-qc-failed.json`。
- **视觉节奏 QC（`source: suggested`，`hard_gate: false`）：** 用自写 Python 算法在抽帧（`5 fps`、`180×320` RGB）上统计活跃帧比、最长近静止段、单帧闪现 pop、硬切数/每分钟硬切率与蓝紫底像素占比。阈值标为 `suggested`（待 #561 Owner 拍板与 30s+ 真片标定）：未达标如实记 `ADVISORY_FAIL` 入回执，绝不改成 PASS 也不置 `production_ready: true`；抽帧缺失（`NOT_RUN`）一律 fail-closed。显式设 `hard_gate: true` 时只接受实测 `PASS`。
- **字幕与安全区：** 唯一字幕层为 HyperFrames captions track，仅用 `opacity` 显隐（禁用 `visibility:hidden`）；版面遵循 HyperFrames 官方 `tiktok`/`reels`/`shorts` 安全区交集。技术门禁通过不替代人工视听说审（`human_review` 保持 `PENDING_HUMAN_REVIEW`）。

