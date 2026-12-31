---
status: research
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 15 · 调研记录入库 · Claude Code · claude-opus-5 · effort max"
---

# 视频生产线路调研笔记：GitHub 开源盘点 + 自媒体最佳实践（2026-12-31）

> 本文件把 #550 线路纠正规范所依据的两路调研（① GitHub 开源项目盘点，② 各短视频平台创作者/自媒体最佳实践）整理成可追溯的笔记：来源、结论、可信度与未核实项。它**不是**规范或授权：生产结论仍以 [视频生产线路纠正规范](2026-12-31-video-pipeline-correction-spec.md)、`docs/CURRENT-STATE.md` 与实际回执为准。
>
> 可信度标记：`[官]` 官方文档/官方仓库；`[厂]` 厂商或项目自述（README / 内置技能文本）；`[社]` 社区/第三方文章；`[二]` 二手转引；`[测]` 本机实测（回执或命令在仓内/本轮可复跑）；`[规]` 规范摘要——原调研会话的逐条 URL 没有随规范入库，只能按名称引用，引用前必须自行核实。
>
> 不含私密信息：没有账号凭据、cookie、私有素材或本地用户名路径。

## 0. 一句话结论

1. **渲染主线**：HyperFrames 0.10.75（HTML→视频，shot-spec 契约）作主链，FFmpeg 负责编码/封装/混音/抽帧，Pillow 12.3.0 + FFmpeg 作独立交叉校验与离线回退；Remotion 4.0.551、Manim 0.22.1、Motion Canvas 3.17.2、Huashu 系列、Easel v0.3.0 只保留为专项/暂停引擎。`[测]`（Round 1–14 仓内回执）
2. **本地 ASR**：faster-whisper（MIT）是解掉 `ONLINE_ASR_BLOCKED` 的可落地选择；隔离 venv 已装 1.2.1，`tiny` 与 `small` 两个模型均在 2026-12-31 实测产出中文文本。`[测]`
3. **开源 TTS 三名候选（CosyVoice / F5-TTS / Chatterbox）都依赖 PyTorch 与 1–3 GB 级权重**：本轮只完成 Chatterbox 0.1.7 的隔离安装（含依赖解析坑），权重下载未完成，中文合成 `NOT_RUN`；再轻量的 Piper 1.9.3 可以装但中文 g2pW 资源（113 MB）未下完，且许可证为 GPL-3.0-or-later，按仓库反模式不进入生产依赖候选。`[测]`
4. **安全区**：平台没有对普通视频公开官方像素表；采用公开资料参数模型里最保守的交集（1080×1920：底部 480 px = 25%、顶部 240 px = 12.5%、左右 180 px = 16.67%，按钮列 x≥900、y≥840），并写进 `config/platforms/video-safe-zone.json` 作为地板。真机验证 `NOT_RUN`。`[社]` + `[测]`（Round 9 / Round 15 像素抽查）
5. **内容/创作者实践**：竖屏讲解以「一个因果链一个画布」、首帧即钩子、静音可读、每 2–4 s 一个节拍、字幕单行 ≤15–16 汉字为主流共识；这些是弱到中等强度的经验信号，不是平台规则。`[社]`

## 1. 路线 A：GitHub 开源盘点（选型结论）

来源：规范 §3「开源项目填充表（GitHub）」（原调研会话产出，逐条 URL 未入库 → 可信度 `[规]`），以及本轮/Round 1–14 在仓内实测过的条目（`[测]`）。

### 1.1 借鉴蓝图（不复制代码）

| 项目 | 许可证（规范记录） | 借鉴点 | 结论 | 可信度 |
|---|---|---|---|---|
| OpenMontage | AGPL | 阶段 manifest + checkpoint + 审批 + 渲染后自检 | 只借鉴设计，不复制代码 | `[规]` |
| OpenDirector | Apache-2.0 | 共享 Project Host、命令校验 + 回执、plan-first、Chat+Canvas+Timeline | 借鉴 Host/回执形态（T5/T6） | `[规]` |
| Easel | Apache-2.0 | 账号画像、五层运营闭环、人工审核发布 | 仓内已以 v0.3.0 pin 接入（`.runtime/easel-v030`） | `[测]` `[规]` |
| ArcReel | AGPL | 资产复用 / 版本回滚 / 费用追踪 | 只借鉴设计 | `[规]` |
| Toonflow | MIT | 画布连线 = 资产引用 / 换资产联动 | 只借鉴设计 | `[规]` |

### 1.2 直接采用 / 能力填充

| 类别 | 项目 | 许可证 | 本轮/仓内状态 | 可信度 |
|---|---|---|---|---|
| 渲染（主） | HyperFrames 0.10.75 | 见其仓库 | 已装（`D:/Toolchains/hyperframes/0.10.75`）；shot-spec 渲染链已实测（Round 1–15） | `[测]` |
| 渲染（编码/封装/抽帧） | FFmpeg 8.1.1 | LGPL/GPL（构建相关） | 已在 PATH，仓内主链合成器 | `[测]` |
| 可选专项 | Remotion 4.0.551、Manim 0.22.1、Motion Canvas 3.17.2 | 各自许可 | 已登记引擎，按需；Manim 在隔离 venv | `[测]` |
| ASR/词级时间戳 | faster-whisper 1.2.1（MIT） | MIT | 隔离 venv `D:/Toolchains/faster-whisper/1.2.1`，`runtime/faster-whisper.lock.json`；`tiny`/`small` 均实测 | `[测]` |
| ASR 词典/对齐 | WhisperX | 见其仓库 | 未装、未测 `NOT_RUN` | `[规]` |
| TTS 候选 | CosyVoice | 见其仓库 | 未安装 `NOT_RUN`（git 仓库 + 多 GB 模型，Windows/Python 3.13 未见可行路径） | `[规]` |
| TTS 候选 | F5-TTS 1.2.2（PyPI 元数据：MIT） | MIT | 未安装 `NOT_RUN`（同样需要 torch + 多 GB 权重） | `[测]`（PyPI 元数据）`[规]` |
| TTS 候选 | Chatterbox（chatterbox-tts 0.1.7，MIT） | MIT | 隔离 venv 已装（`D:/Toolchains/tts/chatterbox/0.1.7`，torch 2.6.0+cpu）；权重 ~3.2 GB 未下载 → 中文合成 `NOT_RUN` | `[测]` |
| TTS 轻量替代（本轮评估） | Piper（piper-tts 1.9.3） | **GPL-3.0-or-later** | 隔离 venv 已装 + 中文音色 `zh_CN-huayan-medium` 已下载；中文音素化需 g2pW 资源未下完 → 合成 `NOT_RUN`；GPL 许可按仓库反模式不作为生产依赖候选 | `[测]` |
| 字幕对齐/断点续跑参考 | VideoLingo | 见其仓库 | 只借鉴，未装 | `[规]` |
| 口型（后期） | MuseTalk | 见其仓库 | 未装 `NOT_RUN` | `[规]` |
| 长转短/竖屏重构（后期可选） | AutoClip、OpenShorts | 见其仓库 | 未装 `NOT_RUN` | `[规]` |
| 编排（若需要） | LangGraph（MIT） | MIT | 未引入；当前 Host 为仓内自研 | `[规]` |
| 生成后端 | ComfyUI（GPL） | GPL | 明确只作能力后端，不当工作台；未装 | `[规]` |

### 1.3 明确不用

ShortGPT、story-flicks、AutoGen、Wav2Lip —— 规范记录的原因：许可证/维护状态不合适。`[规]`

### 1.4 本轮新增的可核实事实（TTS/ASR）

- `faster-whisper` PyPI 元数据：1.2.1，Homepage `https://github.com/SYSTRAN/faster-whisper`，MIT。`[测]`
- `chatterbox-tts` 0.1.7：Homepage `https://github.com/resemble-ai/chatterbox`，MIT（Resemble AI）；依赖 torch==2.6.0（Python <3.14）、torchaudio==2.6.0、transformers==5.2.0、diffusers==0.29.0、librosa 0.11.0、s3tokenizer、conformer 0.3.2、resemble-perth。`[测]`
- Chatterbox 依赖坑：默认解析会选 `numba 0.53.1 → llvmlite 0.36.0`，在 Python 3.13 上直接构建失败（`RuntimeError: Cannot install on Python version 3.13.15`）；加约束 `numba>=0.61` / `llvmlite>=0.44` 后装成功。`[测]`
- Chatterbox 权重（HF `ResembleAI/chatterbox`）：英文 `t3_cfg.safetensors` 2.13 GB + `s3gen.safetensors` 1.06 GB + `ve` 5.7 MB；多语（含中文）`t3_mtl23ls_v2.safetensors` 2.14 GB + `s3gen.pt` 1.06 GB + `ve.pt`。合计约 3.2 GB/模型。`[测]`（HF tree API）
- `f5-tts` PyPI 元数据：1.2.2，Homepage `https://github.com/SWivid/F5-TTS`，MIT 许可字段；依赖含 torch、torchaudio、accelerate、datasets、gradio、bitsandbytes 等。`[测]`
- `piper-tts` PyPI 元数据：1.9.3，Homepage `https://github.com/OHF-voice/piper1-gpl`，**GPL-3.0-or-later**；依赖 onnxruntime。`[测]`
- piper 中文：`zh_CN-huayan-medium.onnx` 63,221,984 B（sha256 `ffa9ef7e…`）来自 HF `rhasspy/piper-voices`；中文音素化走 g2pW（`phonemize_chinese.py`，需 `unicode_rbnf` 与 `g2pw.tar.gz` 112,991,734 B，来源 HF datasets `rhasspy/piper-checkpoints`）。`[测]`
- `sherpa-onnx`（2.0.4，Homepage `https://github.com/k2-fsa/sherpa-onnx`，Apache 许可）与 `kokoro-onnx`（0.7.0，`https://github.com/thewh1teagle/kokoro-onnx`）只做了 PyPI 元数据核对，未安装。`[测]`（仅元数据）

## 2. 路线 B：自媒体最佳实践（跨平台竖屏）

来源：Round 1 研究笔记（`.scratch/spikes/round1-research/`，本机过程文件，未入库）与 Round 9 §4.1 参数模型（已写入 `research/animation/2026-12-31-round9-retest-report.md` 与 `config/platforms/video-safe-zone.json`）。

### 2.1 安全区（1080×1920 竖屏）

| 来源 | 类型 | 说法 | 可信度 |
|---|---|---|---|
| TikTok / Meta / Google Ads 规格（经 recastvideo 转引） | 广告帮助页转引 | TikTok 上/下 240/660、左/右 120；Reels 269/672、65；Shorts 288/672、48/192 | `[二]` |
| clipsmartai / clyper 社区测量 | 社区 | 通用安全框约 x 60–885、y 270–1248；或 上 240 / 下 420 / 右 200 / 左 60 | `[社]` |
| hubstudio 中文汇编 | 社区 | 抖音未公开官方安全区；中文来源顶部 220/288、底部 200/288/380 分歧 | `[社]` |
| HyperFrames 竖屏技能文本（本机 0.10.75） | 厂商自述 | 安全带 y 288–1248、x 120–888；首帧即钩子；静音可读；每行约 8 汉字；镜头 1–2 s、每 2–4 s 新节拍 | `[厂]` |
| 仓库采用的地板（`config/platforms/video-safe-zone.json`） | 参数模型 | 底部 ≥25%（480 px，区间 480–672）、顶部 12.5%（240 px）、左右 16.67%（180 px）、按钮列 x≥900 且 y≥840 | `[测]`（Round 9 定值，Round 13 写入 DNA/T8，Round 15 重渲抽查） |

结论：安全区不是平台对普通视频的正式承诺；广告规格与第三方测量相差 20–200 px。仓库取最保守并集，并明确「真机复核 `NOT_RUN`」。

### 2.2 内容与节奏（可迁移的经验，不是规则）

- 竖屏讲解按「一个因果链一个画布」组织：数字与刻度固定，旁白当前解释的对象入场，避免无动作长停卡与整屏硬复位。`[社]` `[测]`（Round 1 交接 hold/replace 小样本对照）
- 首帧即钩子、静音可读、字幕单行 ≤15–16 汉字、停留 ≥1.2–1.5 s。`[社]`
- 1080×1920、30 fps、H.264 + AAC 是三平台共识；码率 1–15 Mbps 或 8–12 Mbps 来源分歧。`[社]`
- 参考账号拆解（AI趋势报 / 小白debug）来自本机只读参考片，属 `[测]` 抽样观察，不代表平台规则。

### 2.3 未核实 / NOT_RUN（调研层面）

- YouTube Creator Academy / vidIQ 官方页面、B 站官方创作规则与 UP 主教程、抖音官方安全区文档：未抓取。`NOT_RUN`
- 真机（抖音/小红书/视频号 App 内）UI 覆盖区复测：`NOT_RUN`。
- 开源项目许可证逐仓库复核（规范记录的许可证来自原会话摘要）：只在 PyPI/官方入口核实了 faster-whisper、chatterbox-tts、piper-tts、f5-tts、sherpa-onnx、kokoro-onnx；OpenMontage/OpenDirector/ArcReel/Toonflow/VideoLingo/MuseTalk/AutoClip/OpenShorts/LangGraph 的许可证与仓库 URL 未在仓库内留有可核实记录（`[规]`，引用前须自行核对）。

## 3. 来源 URL 清单

### 3.1 本轮（Round 15）核实过的 URL

- PyPI 元数据（`https://pypi.org/pypi/<name>/json`）：`faster-whisper`、`chatterbox-tts`、`f5-tts`、`piper-tts`、`sherpa-onnx`、`kokoro-onnx`、`torch`（2.6.0）。
- 项目主页（由上述元数据给出）：`https://github.com/SYSTRAN/faster-whisper`、`https://github.com/resemble-ai/chatterbox`、`https://github.com/SWivid/F5-TTS`、`https://github.com/OHF-voice/piper1-gpl`、`https://github.com/k2-fsa/sherpa-onnx`、`https://github.com/thewh1teagle/kokoro-onnx`。
- 模型仓库（Hugging Face）：`https://huggingface.co/Systran/faster-whisper-small`（model.bin 483,546,902 B，sha256 `3e305921…`）；`https://huggingface.co/ResembleAI/chatterbox`；`https://huggingface.co/rhasspy/piper-voices/tree/main/zh/zh_CN/huayan/medium`；`https://huggingface.co/datasets/rhasspy/piper-checkpoints/tree/main/zh/zh_CN/_resources`（g2pw.tar.gz）。

### 3.2 仓内 Round 1–14 已记录的调研 URL（抽样；完整列表见来源文件）

官方 / 引擎：
- `https://github.com/heygen-com/hyperframes`、`https://hyperframes.heygen.com/`、`https://hyperframes.heygen.com/guides/rendering`、`https://hyperframes.heygen.com/guides/troubleshooting`
- `https://github.com/remotion-dev/remotion`、`https://www.remotion.dev/docs/license/pricing`、`https://github.com/remotion-dev/remotion/blob/main/LICENSE.md`
- `https://github.com/ManimCommunity/manim`、`https://docs.manim.community/en/stable/`
- `https://github.com/motion-canvas/motion-canvas`、`https://motion-canvas.io/docs/`
- `https://github.com/ZJU-REAL/Easel`、`https://ffmpeg.org/`、`https://pillow.readthedocs.io/`
- `https://github.com/alchaincyf/huashu-motion`、`https://github.com/alchaincyf/huashu-art-motion`

社区（第三方）：
- `https://lookbk.dev/learn/hyperframes-tutorial`、`https://www.cnbugs.com/?p=8651`、`https://dev.to/uplonic/build-and-render-916-videos-in-code-with-claude-and-remotion-2026-4g33`、`https://registry.npmjs.org/hyperframes/latest`

创作者实践 / 平台安全区：
- `https://recastvideo.com/zh/blog/tiktok-reels-shorts-safe-zones`
- `https://clipsmartai.com/guides/safe-zone-overlay-dimensions`
- `https://www.clyper.io/glossary/safe-zone`
- `https://www.mtbyy.com/?p=1242`
- `https://www.hubstudio.ai/zh/resources/insights/douyin-video-specs-safe-zones`
- `https://shortscreator.ai/blog/youtube-shorts-safe-zone`、`https://optimaclip.com/blog/vertical-video-safe-zones-by-platform-2026`
- `https://cloud.baidu.com/article/11415652`

### 3.3 仅有名称、原会话未保存 URL 的条目（`[规]`，不可直接当引用）

OpenMontage、OpenDirector、ArcReel、Toonflow、VideoLingo、MuseTalk、AutoClip、OpenShorts、WhisperX、CosyVoice、LangGraph、ComfyUI、ShortGPT、story-flicks、AutoGen、Wav2Lip。要引用它们时先自行打开官方仓库核对许可证、版本与维护状态；本文件不提供未核实的链接。

## 4. 未实现 / 未核实的调研结论

- 开源 TTS 的**中文合成质量**（自然度、情绪、克隆同意与权利流程）：三个候选都 `NOT_RUN`（权重未下载/未推理）。当前生产旁白仍只走 MiniMax 订阅（含临时系统音色的 `temporary_audition_only` 标记）。
- 任何「平台规则」类结论都不是官方文档原文；仓库把平台词库与安全区都标为占位/参数模型（`config/compliance/platform-wordlists.json` 为 `PLACEHOLDER`）。
- 调研对「自媒体最佳实践」的引用仍是二手/社区为主，没有官方创作者文档原文入库。
