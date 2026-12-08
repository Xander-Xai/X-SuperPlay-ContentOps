---
name: visual-craft-director
description: "视觉质感与音频导演 Skill：锁死共享质感底图、Lucide 图标必填规则、MovingCamera 推拉节奏、灵动 PiP 时机、金句前 BGM dropout_ms 标记规范与 Visual Critic 6 红线帧级自审。"
---

# Visual Craft Director（视觉质感与音频导演）

## 1. 共享质感底图与主题选择规则

唯一权威配置在 `config/design_tokens.json`（禁止自造颜色或纯黑 `#000000`）：
- **`x-superplay-future-intelligence`（未来智能）**：默认 `slate-editorial`（`assets/backdrops/slate-editorial.png`，深石板蓝底 + 暗角渐晕，#FACC15 金 / #38BDF8 天青 / #FB7185 告警红）；备选 `obsidian-studio`、`warm-paper`、`pixel-grid`。
- **`x-superplay-1024`（1024实操）**：默认 `obsidian-studio`（`assets/backdrops/obsidian-studio.png`）或 `warm-paper`（`assets/backdrops/warm-paper.png`），硬性遵守 70% 真实裁剪录屏/证据原则。
- 品牌短名强制读取账号 DNA 的 `display_brand_short`（如 `未来智能` / `1024实操`），禁止泄露完整 slug 或在右上角发生截断。

## 2. Lucide 图标必填规则（禁止无图标空矩形）

- 所有节点卡片、Hook 卡头、列表条目、SlotMatrix 行节点**必须**配置语义匹配的 Lucide 图标（`assets/icons/*.svg`，通过 `src/contentops/media/icons.py` 解析，常用：`brain`, `terminal`, `repeat`, `alert-triangle`, `database`, `memory-stick`, `cpu`, `workflow`, `git-branch`, `shield-alert`, `check-circle-2`, `zap`）。
- 严禁使用 Emoji 替代图标，严禁在节点左上角放无意义的纯数字/空圆圈占位。

## 3. MovingCamera 推拉与转场节奏

1. **Manim 镜头语言**：继承 `TokenizedScene`（基于 `MovingCameraScene`），长镜头必须在故障节点、关键回边或核心公式项触发 `camera_focus_on(..., scale=0.65..0.72, run_time=0.55)`，讲解完该点后在拍尾 `camera_reset()` 拉回全景。
2. **硬切为主 + 章节微溶**：默认 Beat 间使用 `hard_cut`（`transition_duration_s: 0.0`），仅在 `chapter_boundary: true` 的章节切换处允许 `<= 180ms` 的 `xfade`（由 `src/contentops/media/compositor.py` 保持总时长严格不变，AV 漂移 `<= 35ms`）。

## 4. 灵动 PiP 与音频 / BGM Dropout 规范

1. **灵动 PiP 时机**：
   - 正片后半段解释结论或强调对比时，可挂载 `kind: "audio_badge"`（动态 12 柱波形 + 品牌短名 + `icon`）或真实截图 `media` PiP，通过 `trigger_keyword` + `end_trigger_keyword` 锁定起止词，避开字幕区（`subtitle_bottom_px: 190`）。
2. **配音与停顿压缩**：
   - 只使用 MiniMax 原生克隆音（`POST /v1/t2a_v2`，`subtitle_type: "word"`），`tts_speed >= 1.15`（目标语速 `4.8–5.8 chars/s`，静音占比 `<= 8%`），响度经两遍 `loudnorm` 锁定在 `-14.0 ± 0.5 LUFS`。
3. **金句前 BGM 骤停（`dropout_ms` / `dropout_keyword`）**：
   - 在核心破局结论或反转金句前 1 个关键词标注 `dropout_keyword`（如 `"三个硬刹车"` / `"五百倍"`），由 `scripts/m5_production.py` 自动写入 `bgm_dropouts`，在 `compositor.py` 中触发 `0.35s–0.45s` BGM 骤停留白（静音后立刻拉起），叠加 `assets/audio_library/sfx/` 的语义音效（`camera_whoosh`, `node_tick`, `alert_buzz`, `insight_chime`）。
   - BGM 必须来自 `assets/audio_library/manifest.json` 中 `synthetic: false` 且 `rights_state` 已核验的真实曲目，严禁使用合成正弦波冒充生产配乐。

## 5. 交付前必审：Visual Critic 6 红线（任意 1 项不通过即阻塞交付）

每次产出或重渲 `final.mp4` 后，**必须**用多模态 `read_file` 直接肉眼审看 `receipts/qa_contact_sheet.png`（以及关键帧 `work/qc-frames/*`），逐项核查：
1. **零内部工程术语泄露**：无 `HOOK_FULL` / `SLOT_MATRIX` / `cycle_graph` / `.png` / `.mp4` / 假 `01 / 01`。
2. **零原子数字/单位断行**：小数、负数、百分比、延迟、Token 数绝不在行尾拆半。
3. **零黑边/粗暴信箱留白**：实证图/卡片以 2.5D 浮层适配画布，无黑条挤压。
4. **零文本裁切或重影**：推镜/缩放不裁左边字，第 0 帧无双影残影。
5. **零底部/侧边大面积空洞**：主舞台与字幕区衔接紧凑，单卡画布利用率 `>= 85%`。
6. **语速自然明快（`>= 4.5 chars/s`）**：实测 `measured_cps` 在 `4.8–5.8 chars/s`，`silence_ratio <= 0.08`。
