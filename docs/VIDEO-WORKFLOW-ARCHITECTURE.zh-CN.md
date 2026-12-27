# 视频工作流统一架构设计（VIDEO 轨道）

> 目的：在**不照抄图文假设**的前提下，把已经在图文工作流中跑顺的「单主线、显式选账号、防泄漏、正向 Few-Shot、一次集中人工签核、回执可追溯」机制复用过来，形成一条清晰、稳定、无分叉的视频制作主链路。
>
> 涉及现有模块：`scripts/make_content.py`（生产主入口）、`scripts/produce_video.py`（底层诊断/编排）、`src/contentops/workflow/m5_*.py`（各阶段执行器）、`scripts/video_deliver.py`（多平台交付）、`config/platforms/video-platforms.yaml`（平台规格单一事实源）。

---

## 一、核心原则：借机制，不照抄

| 维度 | 直接复用的图文机制 | 视频必须独立设计（不能照抄） |
| --- | --- | --- |
| **账号选择** | `AGENTS.md` 显式选账号规则（仅给主题必须先问 `未来智能` / `1024` / 双号派生） | 同左，锁定到 `content-intent.json` |
| **调研门禁** | `precopy-research/v1` + 与文稿审核同签（不重复打扰人） | 同左，但证据需额外关联**可展示的真实素材锚点** |
| **文案语体** | 共享 `config/accounts/copy-skills/` 与防内部字段泄漏门禁 `platform_audit.find_internal_metadata_leaks()` | **语体轨彻底分离**：视频走 `track="video"`（`VIDEO_REF_SPOKEN` 样本 + 自然口语/语气词 + 220 字/分钟短句 + 前 3 秒钩子），**不套用图文书面腔** |
| **风格/Prompt** | 独立目录，不混用 | 视频继续用 `config/accounts/prompts/<account>.prompt.md`（分镜/时长/视觉配比），图文走 `prompts/graphic/` |
| **视觉生成** | `image_router` 三档回退思路 + `.receipt.json` 旁车回执 + `find_forbidden_image_labels()` 防调试字样 | 视频按镜头类型路由：真实录屏/截图优先 → 矢量动画（Easel / Remotion / Manim / Huashu）→ 辅助静帧；**严禁拿 AI 画面冒充实测证据** |
| **审核节奏** | **先准备齐全（脚本+素材计划+预渲染草稿），再一次性交人集中拍板**，避免改一次重签三次 | 同左：尽量将「口播稿确认 + 预览成片/联系表目视验收」收敛到清晰的 1–2 个关键节点 |
| **发布边界** | 仅停在草稿/离线包，不自动群发 | 通过 `sau`（`dreammis/social-auto-upload`）边界控制，未授权不上传；`production_ready` 只能由人工签核推进 |

---

## 二、视频端到端唯一主链路

```mermaid
flowchart TD
    A["1. 选题与显式定号\n(未来智能 / 1024 / 双号)"] --> B["2. 前置调研与证据包\n(sources/source-refs.json + 素材权限)"]
    B --> C["3. 视频口播脚本\n(copy-skills + track=video Few-Shot\n-> script/script.json + claims.json)"]
    C --> D["4. 脚本校验 & 风格体检\n(m5_script_stage + copy_review --check\n含防泄漏/CTA/前3秒钩子)"]
    D --> E["5. 语音先行（Audio-First）\n(m5_narration_stage -> narration.wav\n+ m5_asr_stage 回检口播)"]
    E --> F["6. 分镜与镜头资产准备\n(m5_storyboard_stage + m5_asset_stage\n+ m5_motion_stage / m5_media_use_stage)"]
    F --> G["7. 合成与字幕\n(m5_compose_stage + m5_subtitles_stage\n-> final/*.mp4)"]
    G --> H["8. 自动双检\n(m5_qc_stage 音画/时长/码率\n+ m5_visual_qc_stage 抽帧联系表)"]
    H --> I{"9. 人工集中验收\n(copy_review + m5_review_stage\n成片/画面/边界)"}
    I -->|驳回微调| C
    I -->|通过| J["10. 多平台交付打包\n(video_deliver.py 按\nvideo-platforms.yaml 适配)"]
```

> **主入口约定**：日常生产统一走 `scripts/make_content.py run`（强制执行账号 DNA、文案审稿、证据链、素材充分性、片头片尾、音画风格 6 大门禁）；`scripts/produce_video.py` 仅作为诊断入口。

---

## 三、各阶段关键设计与现有模块映射

### 阶段 1–2：定号、调研与素材先行
- 若用户只给了主题未指明账号，先按 `AGENTS.md` 让用户选 `未来智能`（源码/架构/为什么这么设计）或 `1024`（实测/翻车/值不值得用）。
- 视频比图文多一条前置要求：**每个核心论点最好绑定真实视觉载体**（精简裁切录屏 / 真实代码截图 / 指标图 / 矢量架构动画），而不是写完稿才发现“没画面可放”。

### 阶段 3–4：视频口播脚本（与图文彻底分轨）
- 输入：`config/accounts/prompts/<account>.prompt.md` + `config/accounts/copy-skills/` + `style_samples.render_prompt_block(account, track="video")`。
- 产出：`script/script.json`（逐拍 `id` / `narration` / `caption` / `claim` / `asset_id`）与 `script/claims.json`。
- 校验：`m5_script_stage.py` 校验引用完整性；`scripts/copy_review.py --check` 自动跑 `copy_format="video"` 体检（检测 AI 套话、内部字段泄漏、前 3 秒钩子、结尾显式 CTA）。
- **口语轨差异**：允许“说白了”“你看”“其实吧”等自然口语和停顿，按 **220 字/分钟**断句，字幕（`caption`）比旁白（`narration`）更精炼稀疏。

### 阶段 5：Audio-First（语音先行）
- 与图文最大的工程差异：**视频时长由真实配音决定，而不是由字数估算拍脑袋**。
- 先跑 `m5_narration_stage.py` 生成真实音轨并测量精确时长；紧接着跑 `m5_asr_stage.py`（`asr_siliconflow.py`）回检漏字、读错专有名词与停顿异常（回检仅作 `DETECTOR_ONLY`，不自动替代人工通过）。

### 阶段 6–7：素材、动效、合成与字幕
- 按镜头 `asset_type` 路由：
  - `1024` 线：精简裁切录屏（65%）+ 矢量框图/数据流（30%）+ 对比卡片（5%）。
  - `未来智能` 线：动态矢量链路动画（70%）+ 局部静态代码高亮（25%）+ 指标对比图（5%）。
- 所有生成/借用画面保留权利与来源回执；字幕由真实音轨时间戳驱动（`m5_subtitles_stage.py`），避免音画错位。

### 阶段 8–9：自动双检 + 一次集中人工验收
- `m5_qc_stage.py` 查技术指标（分辨率、时长、音画同步、静音段、码率）。
- `m5_visual_qc_stage.py` 生成抽帧联系表（contact sheet），检查四边裁切、文字溢出、静态停留超限（`dna.retention.max_static_hold_s`）。
- 人工验收一次看齐：口播顺口度 + 关键画面无错字/无遮挡 + 边界诚实（未伪造实测）。

### 阶段 10：多平台交付（单一规格源 `config/platforms/video-platforms.yaml`）
- 与图文 `graphic-platforms.yaml` 对偶，`video-platforms.yaml` 定义全部平台形状与限制：
  - **竖屏 `9:16` 主线**：抖音、微信视频号、小红书（视频）、快手、B站（竖版派生/后续 16:9 单独微调）、YouTube Shorts。
  - **各平台微调留在下阶段**：封面比例（如抖音 `--thumbnail` `3:4` / `--thumbnail-landscape` `4:3`）、标题长度硬/软上限、标签数与风格（逗号分隔等）、钩子时间窗（`hook_max_s: 4`）。
- 所有未验证/未绑公开账号的平台保持 `PLANNED` / `MANUAL_ONLY`，不静默伪造上传成功。

---

## 四、后续微调清单（留到视频试跑阶段）

1. 将 `style_samples.render_prompt_block(..., track="video")` 接入自动化起草辅助命令（例如一键生成“调研摘要 + 视频分镜 Prompt + 口播 Few-Shot”上下文包）。
2. 为 `B站 16:9 横屏` 与 `抖音 9:16 竖屏` 定义清楚同源裁剪/重排版规则（不要硬拉比例）。
3. 选 1 个真实选题（建议直接用本次 `gaobao-lc-lg-da-20261223` 或下一个 `1024` 实测题）走一遍 `make_content.py run` 端到端实测，像图文一样抓出真实卡点并收口。
4. 参考图文 `image_router` 的 `TRIED_REJECTED` 策略机制，为视频动画/封面模板补一份简洁的实验台账。

## 2026-12-27 创作与视觉审查收口

参见[以真实公开创作样本为依据的专项审查](../reports/audits/video-creative-quality-2026-12-27.md)。既有 `rag_flow` 原生模板按已审 `nodes/focus_notes/focus_weights` 维持状态图位置，并按帧推进当前关系，不要求所有技术解释使用同一模板。字幕优先单行可读字号，阅读压力进入现有回执与具名审核；逐镜早/中/晚保持真实画幅，缺证不通过。保持现有审批和平台边界。
