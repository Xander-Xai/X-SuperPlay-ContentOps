---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-30
---

# T5：同源 PCM 的 ASS 与 Remotion 重点词验证

先在三种样片上确认目标词准时进入和退场。三版使用同一 6 秒、48 kHz 的原创本地语音。语音为三个分别生成的离线 SAPI `Microsoft Kangkang` 词块，在每个 10ms 区间以 PCM 峰值 420 查找首末活跃区，再放进有明确空白的同一轨道。素材由本地生成，未使用参考片声轨。这样的音轨便于核对分配位置；无法推断连读、省音或自然发音下的逐词边界。

| 样片 | 处理 | 输出 SHA-256 |
| --- | --- | --- |
| `550-t5-control-2026-12-30.mp4` | 现有句级 SRT → ASS，整行静态 | `493671c68743648af2bc7ce455985a6a94711ec10fd1995a75cedbb165d0356c` |
| `550-t5-word-highlight-2026-12-30.mp4` | 手工 ASS，同域换色，用现有相对 `subtitles` 路径烧录 | `119e5cabb5220966de78b9c92d6a6809466536caba56e50c4a5f3ddadcc008c9` |
| `550-t5-native-highlight-2026-12-30.mp4` | Remotion 4.0.551 原生字幕层，按同一帧区间换色 | `a8951f293da943acad1e66a61fcdaf3d35eba8718ca14cf056abc5c01c4fb6af` |

三份文件 1080 × 1920、30 fps、180 帧，完整解码退出 0。源 PCM WAV SHA-256 `8414dacb6b7100943a223d83bfd93fc38ca4eab618140ce1013e0bd174e8a3e8`。三份输出的解码音轨 SHA-256 同为 `22a65f7cfb4b9d936eafa546fc188f5d0fd02144618f58f7a0861c8883a95637`。

| 词 | 48 kHz 样本区间 | 点亮帧区间，30 fps | ASS 金色像素数（前/首/末/后） | 原生层金色像素数 |
| --- | --- | --- | --- | --- |
| 入口 | [35200, 58720) | [23, 37) | 7 / 661 / 661 / 7 | 0 / 1323 / 1323 / 0 |
| 等待 | [123200, 143360) | [78, 90) | 0 / 1143 / 1143 / 0 | 0 / 2281 / 2281 / 0 |
| 接手 | [211200, 233280) | [132, 146) | 0 / 1144 / 1144 / 0 | 0 / 2198 / 2198 / 0 |

从 1080p 抽取字幕区域 `crop=850:240:115:1540`。RGB 判定为 R≥205、G≥139、G−B≥40，量化噪声容差 <25，点亮 >100。逐句对照低于容差。金色像素只用于核对状态，字体描画和采样差异会影响总数。开始与结束先向上取到 ASS 厘秒格，再结合样片的 30 fps 取可显示帧。原生层使用同一帧表，以隔离渲染差异。

## T5 决策

先利用既有 authored ASS 支路承载少量经过听审的重点词，原生 Remotion 字幕留给同一引擎控制画面与旁白的作品。取得可复核词级时码、绑定到最终 PCM 摘要、确认真机可读性之前，生产默认保持句级字幕。旧样片的 SAPI 单词事件已观察到越过对应 WAV 末尾，因此本实验用分别合成的明确字块建立技术对照。自然连读的逐词校准、冻结 Easel 主链、真机听审和生产字幕渲染为 `NOT_RUN`。1024 v4.1 成片与其摘要保持原版本。

## Round 9 更新（2026-12-31）：`<hl>` 已接入 shot spec 的 `caption_events`

用户已批准把 `<hl>` 词级高亮接入 shot spec 的 `caption_events`。实现落在 `src/contentops/media/shot_engine.py`，**不依赖自动词边界**（沿用本页的结论：SAPI 自动词事件不可靠），高亮范围由作者在字幕文本里显式标注：

- `caption_events[i].text` 可写 `<hl>词</hl>`；规范化后 `text` 为纯文本，`spans` 为 `{"start", "end", "color"}` 字符区间（不写高亮时事件结构不变）。
- 颜色取事件可选 `highlight_color`（`#RRGGBB`），缺省为 spec `palette.accent`（两账号 DNA 的 `caption_style.highlight` 同为 `#38BDF8`）。也接受显式 `highlights: [{"start": int, "end": int, "color": "#RRGGBB"}]`。
- 未闭合、嵌套、空 `<hl></hl>`、越界或重叠区间、非法颜色都会被 `SHOT_SPEC_INVALID` 拒绝。
- 三个 shot-spec 适配器都支持：`pillow-ffmpeg`（按字素前缀宽度逐 run 着色）、`hyperframes`（行内 `<span style="color:…">`）、`remotion-film`（`line_runs` props + TSX span）。测试在 `tests/test_engine_registry.py`（解析/校验、跨行 run 切分、Pillow 像素着色且只改字幕带、HF HTML、Remotion props、Pillow 可变字重轴回归）。
- 顺手修复了 Round 7 审计的 Pillow 字重缺陷：Pillow 12 的 `get_variation_axes()` 把轴名 `Weight` 返回为 bytes，原实现 `str()` 后永远不命中，实际画的是默认 100（极细）；现按 bytes 解码后 100/400/730/900 得到不同字形掩膜，Pillow 字幕恢复与 HTML 相同的字重。
- 两条账号 DNA 的 `caption_style.highlight_rendering` 由 `DECLARED_NOT_RENDERED` 改为 `RENDERED_SHOT_SPEC`，`highlight_note` 写明范围：shot-spec 适配器已渲染，Easel ASS 烧录支路仍是单一均匀样式。
- 实渲应用见 [Round 9 报告](2026-12-31-round9-retest-report.md) §3：1024 现成 spec 的 11 句加入 `<hl>`（默认 DNA 高亮色），HyperFrames 0.10.75 与 Pillow+FFmpeg 12.3.0 两条成片均完成合成、`video_eval` 与 360px 复核；同一 spec 未加 `<hl>` 的 Pillow 对照证明高亮只改变字幕颜色（字幕带青色像素 0 → 2.5k–5.6k），PCM 哈希与 Round 3 1024 成片一致。生产默认字幕（含 Easy ASS 路径）仍未改；真机听审 `NOT_RUN`。

本机 `550-t5-ass-verification.json`、`550-t5-native-verification.json` 保留采样表与摘要。原稿 ASS 和控制 SRT 与样片同目录。隔离工具在 `.scratch/spikes/H-5/`，入口为 `ass_fixture.py`、`check-native.py`。相关的现有集成入口执行 `python tests/test_windows_paths.py`。
