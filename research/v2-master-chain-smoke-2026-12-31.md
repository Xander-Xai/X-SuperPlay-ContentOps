---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
---

# W2 冒烟实录：HyperFrames + Remotion 单一主渲染链 v2（真实订阅出片）

## 结论（TL;DR）

主链路 v2 已按 Founder 定调真实跑通并产出 MP4：**MiniMax 订阅 TTS（`speech-2.8-turbo`）→
订阅 ASR（`asr-1.0` 词级时间戳）→ `caption_track` 分组 → `plan_scenes`/`build_composition`
（Remotion 模板 Native 翻译，单一 `gsap.timeline`）→ HyperFrames `0.10.84` `check` 硬门禁 →
渲染候选 → 全流解码 + ffprobe 验证 → 原子替换进 `final/`**。全链路一次 TTS、一次 ASR、
零 Easel、零 `remotion render`、零 ASS/SRT 烧录（回执字段 `easel_used: false`、
`ass_subtitle_burn_used: false`）。

样片为**合成测试素材 + 订阅语音**的机制冒烟，不是内容成片；30s+ 双账号正式验收仍
`NOT_RUN`。

## 模块与入口

| 模块 | 职责 |
|---|---|
| `src/contentops/media/caption_track.py` | `asr-1.0` 词级 segments → 非重叠字幕 cue 组（纯函数） |
| `src/contentops/media/hf_scene_templates.py` | `TitleCard.tsx`/`AnnotationCard.tsx` 的 Native 翻译 + `callout_overlay` |
| `src/contentops/workflow/video_v2_compose.py` | `plan_scenes` / `build_composition` / `compose_project_v2`（唯一主链编排） |
| `scripts/render_video_v2.py` | CLI 入口（默认订阅 TTS + 订阅 ASR） |

## 声画解耦与去翻页感的落实

1. **旁白一轨到底**：`<audio id="vo-narration">` 根级单元素贯穿全片（`data-start=0`、
   `data-duration=全片`），画面按镜头切换，声音不随镜头重启——天然 J/L-cut 连续性。
2. **每场都有动层**：`media` 场景背景视频/图（图片加 1.0→1.05 / 1.06→1.0 交替缓动缩放）
   之上叠 `callout_overlay`（半透明标签 chip + accent 条 `scaleY` 生长）；纯卡片场景用
   `title_card` 的 `rise`/`settle` 两种入场交替、`annotation_card` 双卡 `x` 向错时入场
   （第二卡延迟 0.4s）——相邻场景入场模式不机械重复。
3. **字幕唯一归属 HyperFrames captions track**：`data-track-kind="captions"` 容器内
   `.cap` cue 由 `tl.set/fromTo/to` 按词级时间点亮/熄灭，无任何 ASS/SRT。

## 实测命令与数据（本机实测，样片不入 git）

- TTS：`mmx speech synthesize --model speech-2.8-turbo --text <6 句连接文本> --format mp3
  --language Chinese --out work/narration-v2/narration.mp3` → 退出码 0，
  19,620 ms / 315,636 B / 32 kHz。
- ASR：`mmx speech transcribe --file <mp3> --model asr-1.0 --response-format
  verbose_json --timestamp-level word --language zh --output json` → 退出码 0，
  词级 segments（如 `{"id":83,"start":19.12,"end":19.38,"text":"法。"}`）。
- 组装+渲染：`python scripts/render_video_v2.py --project <smoke-project> --slug demo-v2
  --workers 2 --quality draft`（第二批传 `--narration-audio` 复用已合成旁白，避免重复
  订阅调用）→ 退出码 0，状态 `OK`。

成片 ffprobe：**h264 / yuv420p / 1080×1920 / 30fps / 19.633 s**，1 条 AAC 音频流；
`ffmpeg -v error -nostdin -i final/demo-v2.mp4 -f null -` 退出码 0（完整解码无错误）。
成片时长与旁白母时长差 **0.013 s**（≤0.3 s 验收线）。

非静态证明（`media` 场景 l3 中段取帧）：相隔 0.7 s 两帧 PNG sha256
`eeac9028…12e49` ≠ `6251709f…d1fcf`；signalstats `YAVG` 168.515 vs 167.709，
像素确在运动。字幕时段帧（15.0 s）`YAVG` 126.712，非全黑非纯色。
回执 `output_sha256` 与实际文件 sha256 **一致**（`879e45c9…53f90`）。

## 过程中踩到的两个真实阻塞（均已修复，不是绕过）

1. **HyperFrames `check` 需要下载 opencv.js（10.4 MB）+ 两个 haarcascade XML**，
   check 模式限 30 s，本网络下载超时直接 `BLOCKED`。处理：按运行时
   `FILES` 表（含官方 pinned sha256）预先下载三项放入运行时缓存目录
   `opencv/4.10.0/`，逐项 sha256 校验一致后 check 通过。这是环境预热，
   没有关闭任何检查项；正式环境应在装机/初始化阶段预置该缓存。
2. **模板翻译的 HTML 属性引号 bug**：`style="…font-family:"Noto Sans CJK SC"…"`
   的双引号提前终止 `style` 属性，导致卡片丢失绝对定位、check 报
   `css_parse_error` + `text_box_overflow`。修复：属性上下文一律用单引号字体栈
   （`_FONT_STACK_ATTR`），并清掉 captions CSS 块末尾多余 `}`。

## 边界与后续

- `final/demo-v2.mp4`、回执、帧 PNG 全部在 `.scratch/`（gitignore），未入 git；
  仓库内证据以本文档为准（只记逻辑路径）。
- 质量档位 `draft`：机制验证不受 CRF 影响；`looks`/`delivery` 出片为下一步。
- 真实素材 + 30s+ 双账号正式验收：`NOT_RUN`。
- `production_ready` / `publish_authorized` 仍为 `false`，需人工评审回执才能推进。
