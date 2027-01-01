---
status: experiment
canonical: false
issue: "#574"
date: 2027-01-01
---

# v2 主链能力内化与固定：本机零付费真实链路冒烟实录（2027-01-01）

> **分支 / 代码提交**：`feat/574-master-chain-capability` @ `c63d3497ddbaf4f2eb7cd0762da4e31508c8b2d1`
> **Spec / 子票**：#574（子票 #575 已 done、#576 已 done、#577 已 done）
> **性质**：本地机制冒烟（本地旁白音频切片 + 本地合成词级时间戳注入），**零付费调用、零 MiniMax 外发**；不是正式题材成片。30 s+ 双账号正式题材 + 订阅 TTS/ASR 实跑与具名人眼/人耳审片仍为 `NOT_RUN`。

## 1. 范围与输入

- 环境：Windows 11、Python 3.13.15、Pillow 12.3.0、FFmpeg/ffprobe 8.1.1、Node v26.15.0、系统 Chrome（未自动下载浏览器，`browserSkipped: false`）。本地 `extensions/hyperframes-composer` 经 `npm ci` 安装销钉 `hyperframes@0.10.84`。
- 输入旁白：本机已有本地素材 `.scratch` 内干声切片 15 s（`ffmpeg` 转 MP3 48 kHz，不调 TTS）；BGM 为本机已有伴奏切片 15 s。
- 词级时间戳：本地确定性合成 segments（每 3 字一个时间片，注入 `asr_fn`），用于验证 `caption_track` 与 `word-anchor` 接线；正式 `asr-1.0` 订阅路径未被本轮替代或改动。
- 场景覆盖全部 5 种 Native 视觉类型：`title_card`、`formula_reveal`、`derivation`、`annotation`、`media`（合成 Pillow 图卡作为本地 media 素材）。
- 产物与回执全部在 gitignored `.scratch/v2-master-smoke-final/` 下，未提交二进制；回执路径 `receipts/compose-v2.json`（项目目录内），本文记录其测量值与哈希。

## 2. 实测结果（全部来自实跑输出）

### 2.1 `hyperframes check`（真实 0.10.84 CLI + 本机 Chrome 实检）

- `state: "OK"`，`report.ok: true`，`browserSkipped: false`。
- 七域 `errorCount`：`lint=0, runtime=0, layout=0, motion=0, contrast=0, craft=0, audio=0`。
- 先前各轮 warning 收敛：
  - `outside_safe_zone`：初版新模板 11 条 → **0**（按本地包 `safeAreas.js` TikTok + Reels + Shorts 交集布局：`y ∈ [288, 1248]`、左 ≥120、y>840 以下右 ≤780；卡片顶 padding 360 px 含 40 px 动效余量）。
  - `overlapping_gsap_tweens`：1 → **0**（BGM 包络时长按 3 位小数时间戳量化、尾段 0.8 s 淡出无缝衔接不重叠）。
  - `first_frame_empty`：1 → **0**（首屏钩子元素静态 `opacity:1`，第 0 帧即有主信息）。
  - `text_below_floor`：1 → **0**（标签字号 ≥28 px）。
  - `line_unread`：1 → **0**（卡片不再把旁白整句重复塞进 `subline`/`note`，阅读时长不足消除）。
  - `content_overlap`：1 → **0**（`derivation` 步骤改为同一舞台位「先淡出旧步、紧接淡入新步」顺序交接，共享表达式常驻，不叠字）。
- 仅剩结构性/说明性提示：`audio_volume_tween_overrides_gain`（1，我们有意用 GSAP `volume` 绝对增益包络驱动 BGM duck，覆盖 `data-volume` 初值）、`timeline_track_too_dense`（1，info，单文件多镜头提示）、`nested_structure_needs_subcomposition`（6，单文件卡片容器嵌套提示）。

### 2.2 成片与回执（HyperFrames 0.10.84 真实渲染 + 两遍 loudnorm 后处理）

| 指标 | 实测值 | 硬门 / 判定 |
|---|---|---|
| 成片文件大小 | 1,175,745 bytes | — |
| 成片 `output_sha256` | `207e51d3beb1fbdebad949270a88dc2329bbdd6f8a04975602f438b1bfcbb988` | 与实际 `final/` 文件 SHA-256 **完全一致**（`True`），且等于晋升前已 QC 的 `staged_qc_sha256` |
| 编码 / 像素格式 | `h264` / `yuv420p` | PASS |
| 色彩 VUI | `color_space=bt709`、`color_primaries=bt709`、`color_transfer=bt709` | PASS（用 `setparams` 帧级参数 + 输出参数双写） |
| `+faststart`（纯 Python 顶层 box 解析） | `moov` 偏移 `32` < `mdat` 偏移 `17140` | PASS |
| 时长 | 成片 `15.1 s` vs 旁白母时长 `15.0 s`，delta `0.1 s`（容差 `0.5 s`） | PASS |
| 归一前 / 后全流解码 | 归一前通过；归一后 `post_norm_full_decode = true` | PASS |
| ebur128 集成响度（`measure_audio`） | 归一前 **−19.9 LUFS** → 归一后 **−14.0 LUFS**（目标 −14 ± 1.0 LUFS） | `audio_qc.state = PASS` |
| ebur128 真峰值 | 归一前 `−4.4 dBTP` → 归一后 **−1.8 dBTP**（硬上限精确 `≤ −1.5 dBTP`，滤波目标 `TP=-1.9` 留 AAC 余量） | PASS |
| 视觉节奏（suggested，`hard_gate: false`） | `state = "ADVISORY_FAIL"`；`active_ratio = 0.0946`（suggested ≥0.25），`max_static_span_s = 2.8 s`（suggested ≤2.5 s），`single_frame_pops = 0`，`blue_purple_ratio = 0.0404` | 按 #561 治理约定如实记为 `ADVISORY_FAIL` 写入回执，**不误报 PASS、不冒充硬门、不阻塞**；说明慢缩放暗底卡片的全帧 MAD 仍偏低，阈值需 30 s+ 真片标定 |
| 字幕像素存在性 | 在 `(x=120..776, y=1000..1248)` 字幕带抽 5 帧亮度极差：`[255, 255, 255, 140, 255]`（0–255 满幅白字对比），并人工 ViewImage 确认字幕清晰可读 | 证实字幕真实上屏 |
| 词锚点接线 | 5 个场景 `timing_source` 全为 `"word-anchor"` | 词锚点驱动入场生效 |
| 主链契约指纹 | `master_chain_profile_sha256 = e5647b1d709edac691f54fd31f288e4ae9f9e2812a30d9e9600f9c4006fd328d`；`composition_inputs_sha256 = b76a110b6f620bd34d1784f61f90dafb0ba6a030257e45feb7fe60d51a465c77` | 与 `config/media/video-master-chain.json` canonical JSON 复算一致 |
| 治理边界 | `production_ready = false`、`publish_authorized = false`、`human_review = PENDING_HUMAN_REVIEW`、`easel_used = false`、`ass_subtitle_burn_used = false` | 不变 |

> **2027-01-01 注（合并后复审跟进 PR #589 补记）**：上表 `master_chain_profile_sha256 = e5647b1d…` 是当时 `config/media/video-master-chain.json` 的实测指纹，保留不改。T5 后续与合并后复审更正了该 profile（`master_chain.tts_model` 由 `speech-2.8-turbo` 改为 `speech-2.8-hd`，`decision_refs` 增加 `ADR-031`）；更正后的规范指纹为 `8ab90d568054635613f7bfad08e2e578a9239d1d8f60fb799f5abb153e0ceb3c`（`profile_sha256` 对 canonical JSON 复算）。

### 2.3 过程中真实发现并修掉的问题（本报告证据链的一部分）

1. **W2 遗留字幕整片不可见 bug（DOM 有字幕 ≠ 成片有字幕）**：原 `.cap` CSS 带 `visibility:hidden`，而入场 `fromTo` 只动 `opacity`、无 `autoAlpha`/`visibility:visible` 恢复，结尾 `tl.set` 又写回 `visibility:hidden`。W2 冒烟只核对了 DOM 与不同场景背景的 `YAVG`，未发现。本轮抽帧 PNG 人工目检发现无字幕后，加红灯测试锁定「字幕显隐只走 `opacity`，禁用 `visibility:hidden`」并修复，重渲后抽帧确认字幕上屏。
2. **离线 `ffmpeg`/`ffprobe` 在 Windows 继承控制台 stdin 偶发退出码 `3221225786`（`0xC000013A`）**：改用仓库 `process_utils.hidden_run` 并给 `ffmpeg` 加 `-nostdin` 后稳定（`ffprobe` 不支持 `-nostdin` 参数，保持无此参数调用）。
3. **`setparams` 显式 BT.709 VUI**：仅写命令行 `-color_primaries/-color_trc` 会被输入帧属性覆盖导致 ffprobe 读到空值，补 `setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv` 后三参稳定 `bt709`。

## 3. 单元与集成测试证据

- `python tests/test_video_v2_compose.py` → **70 tests OK**（本机装 vendor gsap，未发生 skip）；`git diff -- tests/` 在每次绿灯后字节数为 0。
- 新增测试覆盖：profile 销钉与漂移拒绝、`OFF_MAIN_CHAIN_ENGINE` 守卫、canonical SHA 与回执绑定；`formula_reveal`/`derivation` 白名单与窗口预算、非重叠交接与末步驻留、CJK 1.0em 字宽下限、全模板 `font_size_px` 兑现、`plan_scenes(caption_track=...)` 词锚点、按镜头时间窗的 `highlight_terms`、BGM duck 乱序输入合并；`loudnorm` 参数与 JSON 解析、纯 Python MP4 box 偏移、精确 TP 上限与 0.0 LUFS 不误判、灰度帧 5 参推断、QC `NOT_RUN` 绝不聚合为 PASS；以及**不 stub QC 编排**的真实 FFmpeg `compose_project_v2` 端到端测试（仅在 `hyperframes_render` 适配器边界与 `asr_fn` 边界注入，产出真实编码 MP4 走真实 loudnorm/ebur128/decode/staging 晋升）。
- CI 说明：CI 干净环境未安装 `extensions/hyperframes-composer/node_modules` 时，既有 `_NEEDS_VENDOR_GSAP` 装饰器按 #572 既定策略显式 SKIP（仓库测试 harness 单独计 skipped 数，不算 `All passed` 假绿）；无 `ffmpeg` 时才跳过真实 ffmpeg 用例（CI 预装 ffmpeg，会实际执行）。

## 4. 仍为 `NOT_RUN` / 后续门槛

- 30 s+ 双账号正式题材、真实 MiniMax 订阅 TTS + `asr-1.0` 在线调用、人耳盲审与人眼审美验收：**`NOT_RUN`**。因此 legacy `make_content.py run`（M5）切流仍按 ADR-026 D4 分阶段推进，不在本切片强行切断。
- `visual_qc` suggested 阈值（E10/E11）开硬门：等 #561 Owner 拍板 + 30 s+ 真片标定后再开；当前 `hard_gate` 保持 `false`。
- 外部引擎离线预渲 L-D Media 片段（Manim/Motion Canvas 产 MP4 作为 `<video muted>` 素材）：本切片未实现，运行时仍不进主链。
