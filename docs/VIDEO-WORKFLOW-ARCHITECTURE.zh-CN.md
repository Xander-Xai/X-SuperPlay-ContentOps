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

> **主入口约定**：日常生产统一走 `scripts/make_content.py run`（强制执行 8 道门禁：`account` 账号、`copy_review` 文案审核、`evidence_links` 证据链、`asset_sufficiency` 素材充分性、`avatar_bookends` 片头片尾、`style_audio` 风格/旁白、`runtime_readiness` 运行时就绪、`precopy_research` 写前预研）；`scripts/m5_production.py` 与 `scripts/produce_video.py` 仅作为调试/内部诊断入口，不得用于正式生产。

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

## 五、质量协作 SPEC（2026-12-27）：先对齐完整出片，再完善创作

### 5.1 范围与证据基线

本节是本轮对“为何 ContentOps 能导出视频却不能稳定做专业成片”的需求、实现、验收统一边界。取 protected main `1c6f65396de9ddd1e5701add5a1d8b3e9e5d2953` 核对；远端 [#481](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/481)（c5eef53b）和 [#482](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/482)（0ffca46）仍是未合 Draft，不算主线。上一轮的实际静音 Git 原创诊断只证明局部设计迭代，未取得作者最终审美、真实声音或平台验收。

采用 [Dev-Workbench AI Hero / Matt Pocock](https://github.com/Xander-Xai/X-SuperPlay-Dev-Workbench/blob/main/README.md) 的 `grill-with-docs → to-spec → to-tickets → implement` 工作方法。需求已由作者反复确认（内容深度、动态画面、语音、风格按题材、整体配合）；本次不重复提问、不造新导演系统。手工执行设计澄清、规范、现有Issue切片、正反测试与独立复验；不是声称在个人宿主调用原生斜杠命令。

### 5.2 专业维度：质量不是所有量化指标之和

下表是有实际入口、有交接责任的验收矩阵，**不是臆定权重的评分器**。机器测试只证明已测属性，作者/独立观众负责内容和感觉，真实平台另验。低价、快剪、3D、BGM、过多动效、粉丝量都不是专业度代理。参考 Mayer 对教学视频的 [时间/空间邻近、信号、逐层解释原则](https://doi.org/10.1017/CBO9781139547369.015) 与[作者综述](https://www.sciencedirect.com/science/article/pii/S2211368121000231)：相关文字与画面同刻出现、无关装饰减少、逐步显主关系；不因减少冗余否定必要的无障碍字幕。

| 维度及优先级 | 什么叫好；什么叫差 | 实际仓内入口及旧缺口 | 最小整改、交接及验收责任 |
|---|---|---|---|
| Q01 选题、受众、作者价值 P0 | 1024 要解决实际工具/业务任务，未来智能要讲机制、取舍、失败边界。标题或封面承诺在作品内兑现；不能只选热门词。 | `ContentIntent`、账号DNA、路由、`preresearch` 已存在；热门/点击≠原创增量，尚无三题材同龄真实观测。 | [#295](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/295)：真正读者问题进同一研究包，作者确认价值；独立盲读只看标题能复述目标，真人批准选题。 |
| Q02 Grill Me、资料、独立结论 P0 | 有自己做过的实验、可靠证据、明确未做/不可泛化的部分；不流水复述。 | `creator_grill.py` 五维（观点、真实经历、取舍、情绪/开头、边界）、`preresearch.py` 及 claim/source ledger；不能用同名清单代作者回答。 | [#295](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/295)、#173：保留现有签前门，已审证据ID随稿件→镜头。#481 论文页定位/分镜结构为候选；作者确认论断，自动检查引用/变更与权利。 |
| Q03 叙事、教学、文案 P0 | 一段只兑现一个问题；概念、例子、中间结果、限制有顺序；口播是人说话，不是文章朗读。 | `copy_quality.py` 只看提示性特征（疑问/数字、具象、CTA等），并非质量/原创预测；`copy_review.py`、`m5_script_stage` 绑定稿与证据。旧 benchmark 部分依逐字稿，不等同全画面教学策略。 | #290/#295：脚本冷读、口播试听；复杂技术先预告关键关系再拆解，实测类先说任务/原始状态。不是硬塞关注词或3秒钩子；竖版开头可测，深讲节奏不同。 |
| Q04 导演意图与跨镜头表达 P0 | 每个动作回答“观众现在理解什么”，前后状态和镜头顺序说清，选择静帧/真实操作/比较/矢量/空间动效有理由。 | `visual_shots` 已有 segment/role/evidence_ref/visual_focus/variation，`visual_route.require_authored_shots` 核权利素材；`motion_planner` 自动语法是候选，关键词共现不证明架构关系。 | [#292](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/292)：复用已审字段和现有显式 `animation_type` 参数，不用任意猜关系代作者。把 `visual_focus` 写“名词对象＋当前可见变化”，将动作前中后与 `evidence_ref` 并排审。人审内容真值/是否真的需要动；机械核角色、ID、时码。 |
| Q05 拍摄与 A-roll P0 | 真正说明/演示所需的原始素材，声音自然、画面聚焦、状态连续，私人界面裁切处理。 | 現有 `local_assets`、`visual_route`、source rights、账号DNA限制。1024可有合法裁剪操作；未来智能禁止手动录屏但可合规真实静态证据。不能强加头像、克隆声音或他人素材。 | #292/#199：按账户政策使用本人录音、合法屏录/证据或无脸技术说明；真人确认实操内容/源文件，审核原始→安全裁切；缺授权标BLOCKED。 |
| Q06 B-roll、信息图、代码、公式 P0 | 每幅辅助画面有信息贡献，直接证据对应真实观察，解释图不冒充实测；公式变量/程序输入输出可复查。 | `storyboard_adapter`、claim/asset/rights gate、`m5_asset_stage`；Easel/Remotion/Manim均可供局部解释（并非任意载入就生效）；#481 未合。 | #173/#292/#293：先选素材与意图，再选最少引擎。真实资料与重绘说明明确。数学保留实体ID和颜色，变化关联实际变量；代码只高亮相关行/结果。自动核哈希/权利/格式，独立读者复述关系、验证数值。 |
| Q07 视觉设计、摄影构图、字体色彩 P1 | 容易定位焦点、稳定空间语义、字清楚、留白、安全区不过度拥挤；横屏与竖屏重排而非拉伸。 | 账号palette、模板/渲染、`qc_visual.py`；主线仍可能把横屏压到固定竖比例、短片画面末态缺失；修复候选#482，不计 main 已修。 | #292/#294：原比例三点采样和真机缩略检查；不同题材可不同风格，非单个Transformer模板。主视觉+封面独立冷审；手机实际显示/遮挡/颜色对比均需看成品。 |
| Q08 剪辑、节奏、声画同步 P0 | 阅读时间足够，某句解释时视觉对象恰在，不提前泄露结论、也不切掉末动作；停顿有意义。 | **本轮确证跨阶段根因**：原 `motion_planner`、`m5_motion_stage` 和 `m5_storyboard_stage` 各算时间，前后二段静音漏出片；Easel固定上游实际从0串联 duration，忽略绝对start/end；短Huashu原先按最小2秒原生尺排cue，实际短slot trim掉末动作。 | **本PR P0** 统一当前录音总长和逐镜毫秒槽位，所有阶段、事件和回执用同一时钟。源音轨与SRT不重采样、不改cue；真合成时验证全长/首尾，不能把事件起点证明当最终动画完成。旧审批/回执不冒充当前，未完成的镜头需重排/分镜。 |
| Q09 动效与引擎适配 P1 | 运动是呈现状态变化（披露、聚焦、比较、连续变换），3D仅用于空间有解释优势；不能把通用缩放/彩卡当好作品。 | `animation_backend`、`motion_planner`、Huashu、Remotion、Manim原生子片端口；此前原型8秒被冷审拒，16秒独立矢量修后仅语义诊断通过，不是生产成片。 | #292/#293：已审结构交给相应真实工具，输出登记回原M5；源引用、模板和时钟指纹可核。原生运行阻断须标明；无沙箱绕过禁止。实际运动过程须真人盲审，不以工程渲染通过替代。 |
| Q10 口播、发音、表演 P0 | 真人/授权TTS自然，读对多音字、专业缩写、数字；情绪/停顿随内容变化，背景噪声不影响表达。 | `m5_narration_stage`、`m5_pronunciation`、`m5_asr_stage` 已有回听计划、测量与外发/计费边界；样本ASR对Git有误识，机器不能保证真实发音。 | [#291](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/291)、[#320](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/320)：作者先确认词典和口播；ASR/编辑可指出有风险的cue，声轨变更撤销旧听审。需本人实际声音/授权/人耳；未来可本地ASR，不默认调用第三方。 |
| Q11 音乐、SFX、混音 P0 | 人声始终可懂，音效仅提示事件，配乐不抢、首尾完整、不突响；无音乐可以更专业。 | BGM库、`m5_bgm_library_stage`、固定Easel混音及FFmpeg混音已有机制；旧混音计算窗错误按首末发声、本轮收口。普通 media_use 的 SFX 仍只用绝对 at 与静态音量（m5_media_use_stage→storyboard→Easel），不自动跟随语义cue；改稿后必须复核，不能宣称持续ducking或听感通过。 | [#294](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/294) 核实际时长、LUFS/峰值及结尾，不把 [EBU R128](https://tech.ebu.ch/publications/r128/) 广播目标当各短视频硬阈。后续复用当前cue ID＋相对偏移记录（不增加第二声音引擎），任何音轨改变重新审核SFX位置。实际声音听感由人确认；合法自制/授权音或静音，绝不复制对标音轨。 |
| Q12 字幕、双语、辅助可及性 P1 | 字幕忠实内容、术语准确、真实时间、可在目标设备读完、不挡图；单行优先但不过度缩字，长双语按语义分段。 | `m5_subtitles_stage` 时间覆盖与`assemble_easel` 烧录指纹；#482 已候选新增自然断句和阅读压力，但未合。m5_bridge 的逐beat默认 narration=caption，字幕尚不等于中文精简和英文译文；仅单行格式不能证明实际不换行。 | #291/#294：专业 [DCMP原则](https://dcmp.org/learn/599-captioning-key---elements-of-quality-captioning) 与[简中字幕规范](https://partnerhelp.netflixstudios.com/hc/en-us/articles/215986007-Chinese-Simplified-Timed-Text-Style-Guide)作审稿参考，非平台统一规则。时词对齐/术语、真机阅读与遮挡，真人检查忠实双语。 |
| Q13 包装、原生平台、实际成品 P1 | 标题/封面/简介能独立理解、原生画幅适配；正确版本可打开、账号/权限/上传和公开URL分开。 | `video_specs`、`video_deliver.py`、已有 platform registry/rights/人审；[平台转码后可能引起音画错位](https://www.feishu.cn/content/article/7584000469945552085)是公开团队经验，不由本地QC证明。 | #199/#290：B站横版章节保留证据细节，抖音/快手竖版围绕问题，小红书封面能读，视频号转发能理解。真实原生编辑器/发布权限/播放需本人授权；人工 URL 登记，不能以CLI回执/导出当发布。 |
| Q14 独立审阅、复盘、经营收益 P2 | 不看脚本的观众可以复述、复算或完成操作；反馈驱动下一次，项目节约时间/返工而非纯工程量。 | m5 人审绑定当前成片、`qc_video/qc_visual`、已有真实指标观察机制；历史CI通过不代表质感，缺数据非零。 | #290/#199/#295：同龄24h/72h/7d看有效问题、回看原因、投入时间、真实获益；[YouTube官方留存](https://support.google.com/youtube/answer/9314415)峰值也可能困惑，不机械推广。无真人/账号/同龄数据记未验，不承诺点赞、收入。 |

### 连续机制段的分镜复核

两个账号在 DNA 声明连续性清单。用现有 `storyboard.visual` 记录相邻节拍共有的对象、交接前后的可见状态和观众焦点。讲同一机制时保留对象与已发生的结果，换章时交代新的焦点。同一单引擎对照应固定题材、素材、口播、字幕时钟和画幅。1024 比较实际导出时保留两个版本的标签、相同源时码和易读的裁切范围，单独注明像素抽样区域。未来智能优先保留同一机制的状态锚点。

用 `python scripts/check_account_dna.py --json` 核对清单与提示章节。检查导出时先静音确认观众能追踪对象，再在手机尺寸检查最密画面，最后伴随原声检查交接时刻。样片、技术质检和具名人工审阅是各自的证据。回填证据与选取吸收落点见 [#550 吸收回路](../research/animation/2026-12-30-absorption.md)。

同一字幕区域和说明区的切换应先结束旧文字，再进入新文字。抽检转场起止附近与中间帧。比较两种情况时，保留对象轮廓并显式标记当前回放，画面状态和坐标轴使用同一示例计时。旁白先绑定实际 PCM 时长，字幕与动作复用同一节拍，再核对尾段静音和最后关键状态。

机器对标验收补充四项可复验底线（见 [#550 双账号机器对标报告](../research/animation/2026-12-30-machine-benchmark.md)）：（1）标准化输出及 `scripts/assemble_easel.py` 本地字幕烧录重编码均必须带齐 `yuv420p`、`color_range=tv` 与 `bt709`（`colorspace`/`color_primaries`/`color_trc` + H.264 VUI）完整三元组，由 `scripts/qc_video.py::color_metadata_check` 拦截全范围 `yuvj420p`/`pc` 并报告残缺三元组；（2）9:16 竖屏主体占满安全中区，避免下半屏留出超过 40% 无意义空白，右侧留出抖音交互按钮边距，卡片内外不重复叠写相同小标题、结论高亮边框留足左右内边距防贴边切字；（3）避免超过 3 秒全画布静止（含慢看证据停帧与片尾停留）及等长机械句间静音；（4）分屏对比叠加固定参考基准线或放大位移提示、展示区域灰度/像素读数时标出实际采样 ROI 框，确保 360px 手机端一眼分辨差异，且内嵌素材零动态标签遮挡槽位文字。

### 5.3 两类作品共享作者研究，不强行共享表现

| 验收用的同一主题（例：一个真实 Git 合并实验） | 未来智能：工程机制深讲 | 1024：真实任务与实测 |
|---|---|---|
| 读者目标及起点 | 先问“何谓共同祖先，为什么文本无冲突不等于业务正确？” | 先问“两个同事分别改配置，是否能安全合并？” |
| 研究与证据 | 从共同祖先、本侧/另一侧实际文件差异，展示真实值与限制。 | 真实命令、原始配置、失败/边界、最后结果，来源相同。 |
| 导演动作与镜头 | 同一DAG节点身份固定、变化值逐项引入候选；允许静态真实证据特写，禁止账号未许可的手动录屏。 | 依法裁剪获准的实操录屏，以操作步骤与实际输出为中心；只用图示补充难懂因果。 |
| 口播/节奏/平台 | 术语先解释，足够停留复算，大图为横版重排。 | 竖版以一个问题及一个结果为主，手机安全区按实际UI核。 |
| 最终独立盲审 | 能复述为什么比较Base、另一侧改变什么、合并为何不必然业务正确。 | 不看脚本能完成任务或指出不能使用的条件；不因短时“爽”删证据。 |

不规定每期都要同引擎、同画幅、同样的时长、章节数或3D。统一的是下游所需的真实来源、作者判断、镜头目的、同一计时、权利及审核。

### 5.4 对标证据分层：本轮只引用可核实的事实，不把观看受限冒称实播

| 平台/代表资料 | 证据强度与具体动作 | 可借方法 |
|---|---|---|
| B站 3Blue1Brown [官方双语 Attention](https://www.bilibili.com/video/BV1TZ421j7Ke) + [作者图解](https://www.3blue1brown.com/lessons/attention/#keys) | 之前Dot云实看作者图解：同一词实体不移动，相关键/查询亮、其它暗退；矩阵点大小表示强度，取单列归一化再回填；B站章4:29/11:08/13:10/19:19。此次未连续播放；不复制源画面、脚本或音乐。 | Q03/04/06/09，持续对象和数学关系。 |
| B站 [做视频的洛唐](https://www.bilibili.com/zh-Hans/video/BV1NprhBPEtR/) · [灼落f观片笔记](https://www.bilibili.com/opus/1159151449166315544) | 云端实际核两张00:40公开原帧：[前](https://i0.hdslb.com/bfs/note/b88f76ba489b3cd60a20929f0f926909eebee728.jpg) / [后](https://i0.hdslb.com/bfs/note/53942c076d7003f2c4a27554308365de66b0d587.jpg)，保留节点位置并加分组色带。公开笔记02:08–02:54写稿/草图，03:35–04:31逐镜动画/配音；不是此次逐帧观影。 | Q03/04/08：口语→分镜→真实动作→对音。 |
| B站 [李沐 Transformer](https://www.bilibili.com/video/BV1pu411o7BE/)，[作者索引](https://github.com/mli/paper-reading) | 作者原索引列1:27:05含论文，ResNet不同概览/精读时长。未核连续画面。 | 深讲不套用统一快剪节奏。 |
| 抖音 [何同学快充实验](https://www.douyin.com/video/7159140560928836900)，[同一实验另一问题](https://www.douyin.com/video/7159135479307291911)，[当时媒体观察及原生截图](https://newrank.cn/article/detail/21584) | 既往实际目视横/竖口播对照及双列手机实验图，竖版近景重拍/值分置、保持双列。媒体采样非原片连续播放，传播投入等不知，不能把数据归因给某种剪法。抖音[官方价值说明](https://trust.douyin.com/article/15360?channel=trust&enter_from=copy_link)强调获得、表达等，不是机械钩子模板。 | 1024实测、B-roll证明、单问题竖版重排。 |
| 小红书 | 同期媒体账号页截图，人脸与独立问题标题组成封面；没有核原生逐镜、用户代表性及真机。 | 封面、手机实看；不声称可自动投递。 |
| 视频号 | 媒体观察同源内容重剪竖版；[AI调研员原创站点](https://aitanyan.com/videos/)声明原始来源及静音理解。未验证头部排名、真实账号或原生完整视频。 | 转发者能读懂，静音可理解；真实内容/原生验证待做。 |
| 快手 [开发者课堂 Excel 罗老师](https://open.kuaishou.com/docs/developerSchool/outstandingCase/excelLuo) | 原生采访[采样图](https://s2-11680.kwimgs.com/kos/nlav11680/mp_cms/2_1677571638661.ed1f59bb5ba3e346.png)：现实办公求助、底部字幕叠字可见；作者自述停用影响对白的带词背景；非完整视频。 | 任务情境、字幕安全区、不强配乐。 |
| YouTube [Fireship Git 100 seconds](https://www.youtube.com/watch?v=hwP7WQkmECE) | 实际公开页面117秒、作者章0:09/0:33/0:39/1:12/1:30；0秒的自动字幕将Git误识，缓冲未正常见画，不报视觉。 [StatQuest Attention](https://www.youtube.com/watch?v=PSs6nxngL6k)公开章5:34算例、13:27预测；[Karpathy课程作者页](https://karpathy.ai/zero-to-hero.html)及[源码](https://github.com/karpathy/ng-video-lecture)可知真实实现。 | 用章节事件、验证术语，以及读者复算能力，不只讲“快”。 |
| 影视团队流程 | [影视飓风2026工作流](https://www.bilibili.com/video/BV16woRBfEsH/)、[创作团队公开案例](https://project.feishu.cn/home/customers/mediastorm)明确策划/拍摄/收音/剪辑/动效/调色/版审；[公开课程目录](https://www.bilibili.com/cheese/play/ep2564150)独列这些职责。未购买、未观看付费课程。 | 工作交接以实物和版本为准，精细质量来自协作和取舍。 |
| X | 未取得该题材可核验原生视频，不冒认已看；图文与视频依现有正式范围。 | 按合法账号权限待验。 |

### 5.5 引擎取舍与已有能力接入顺序

- 固定Easel角色：总合成/合法字幕与声音混合、选定离线技能参考、适用报表图。固定pin不升级、不启动外层OpenClaw，不同步账号、私有台账、评论/发布。#481 对 114 份冻结技能发现与实际论文/结构预检已有独立候选证据；114不是114能力已生产。卡片浏览器隔离和真实成图阻断仍在。
- [Manim Community](https://github.com/ManimCommunity/manim) MIT，适合原始数学变量、公式项变形；[3B1B作品场景](https://github.com/3b1b/videos/blob/master/LICENSE.txt)另有 CC BY-NC-SA，不复制商用。 [manim-voiceover](https://github.com/ManimCommunity/manim-voiceover/blob/main/examples/bookmark-example.py) 参考词语锚点而不默认网络TTS。
- [HyperFrames官方](https://github.com/heygen-com/hyperframes) 以及 [Remotion 帧插值](https://www.remotion.dev/docs/interpolate) 用实际时间边界构成可编辑子片。Remotion为源公开专有许可，按[官方许可](https://www.remotion.dev/docs/license/pricing)选用，避免自动购买。HyperFrames主代码 Apache-2.0，第三方资源另核。原生真实渲染缺证/无隔离浏览器保持阻断，不开--no-sandbox。
- [Transformer Explainer](https://github.com/poloclub/transformer-explainer) MIT 是GPT-2真实交互，不误当原始论文全部架构；不为了安装而下载600MB模型。已审公式计算/代码实验由本仓生成可核值。
- [FFmpeg](https://ffmpeg.org/ffmpeg-filters.html)沿用合成、audio duration/loudnorm/sidechain能力；loudness和剪辑时钟只说明工程属性。 [faster-whisper](https://github.com/SYSTRAN/faster-whisper) MIT 如真实授权有必要，在既有ASR门内评估本机逐词与VAD；本轮不安装、不上传录音。
- [OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) Apache-2.0 可供编辑器交接格式借鉴，仅在现有主时间轴确有导出需求时使用，不另建权威剪辑状态。不要把编辑器交换格式当渲染器。
- 选型接受条件是实际创作/审阅收益：在同一内容、素材、声音和人审要求下，比现有方法少返工或改善学习效果，可重复则集成；不能证明价值或运行时阻断则保留候选、拒绝空壳。

### 5.6 本轮最小工程切片：唯一贯通画面时钟（P0）

案例证据：过去合法导入音轨第一句0.75s才开口，最后一句3.5s结束而真实总长5s时，旧拼接只按每shot.duration串接成2.733333s；字幕仍在绝对时码，0.4s已经出现第二镜。不是审美推测，是独立云机冻结Easel原生实际合成。以前还在运动计划里按最小2s渲染器时长排cue，而实际语音决定的镜头可能1.83s，尾动作不可见。

**实现约束（现有 M5 无新工作流）：**
1. `planned_visual_slots` 由已测 `narration.lines + duration_s` 及既有 `visual_shots` 定唯一完整音轨区间。内部按既有相对时长、毫秒边界，首镜承担开头真实留白、末镜承担尾部真实留白；不提前移动内部镜头，不改SRT/声音，不插假静音。旧有生成可通过现有调度语义复用；新正式路径缺完整测量不自动推测。
2. `motion_planner`、`m5_motion_stage` 和最终 storyboard 均复用此合同。2秒是部分渲染器限制，不是观众看到的长度；`fit_cues_to_retained_slot` 仅放置真实保留区间内的动作起点，明显过密导致不同事件在同帧重合时失败并建议拆镜。自动候选尾部可作引擎所需冗余但不能装有效动作；显式手工原生 clip 的语义末态未知、时长不合则先重排或拆镜（一个帧仅容编码舍入）。关键动作全部实际完成并可理解仍属抽帧/真人观看验收，不能用事件起点冒充。
3. 当前 `motion-stage.json` 绑定同一已测绝对 cue（包括各行start/duration）、完整音轨总长和 canonical slots 的摘要。换声音、重定时或换导演分配使旧收据无效；重新渲染必要动作，现有权利/人工审批保持。语音之外的素材时间锚点仍须作者确认。兼容无旁白的诊断入口不产生可挂载正式motion时钟。
4. 同一全时轴为现有 BGM 库测量及真实SRT，不重复从首末发声时段猜总长。`_program_window_s` 采用已实测总长，0 到全片尾部均参与测量；实际媒体时长与声明偏差超过50ms、无实测总长或 cue 越界应阻止混音。普通 SFX 相对 cue 绑定不在本轮，必须保留人审。
5. 验收正反例：首有停顿/中间停顿/尾停顿，首尾覆盖、不动原SRT；多镜非均等权重与真实毫秒一致；超短动作、已测声轨重定时、显式clip超尾、auto-cue超尾均阻止虚假通过。原生Easel冻结上游须实际输出当前完整5秒，且真实解码可看到0.4s第一镜、3.2与4.7s末镜。工程视觉合成不证明声音可懂/主播表演/创作质量。

本次真实 Dot 云对照（非正式作品）：
- 冻结原生 Easel 合成：5秒合法校准静音 WAV、原创新色卡诊断（不是成品），旧时长2.733333s，新时长5.000000s；0.4s旧第二镜、新正确第一镜；3.2s/4.7s旧无画面、新正确末镜；SRT 字节摘要未变（前缀 `4b075728bd7e`）。
- 同一实测1.83秒保留槽、原生2秒素材：旧规划的末动作起点1.9秒不可见；新规划1.73秒包含在保留片段内。此为真实代码计划计算，非原生动效成片。
- BGM 真实FFmpeg混音测量采用本次自制校准信号（非音乐）；3秒程序完整窗相对于错误1秒窗增益相差>3dB，按独立测量18dB目标余量误差≤0.05dB。相关4项正反工程测试通过；非真实人声/商业音轨，不证明审美听感。
- 同一候选源的专项隔离投影共13项 planner/dispatch/retained-slot/stale motion 测试通过。另独立2项 canonical 对齐及上述4项混音测试通过；测试了实际 Python 调用，注入适配器的用例只证明调用前拒绝/回执, 不冒充原生渲染。全仓测试/CI须另在同一提交确认。

### 5.7 Matt 任务树与停止条件（原Issue作为权威，不建重复票）

- **P0 #295 → Q01–Q03**：本人提出/确认读者任务、观点、真实证据和边界；能签前才写。#295兼顾跨图文复用，不要让未完成图文全平台阻止视频小范围用例。
- **P0 #292/#294 → Q04/Q08/Q11**：本候选时钟合同、失败拒绝、同一真实合成证据；依赖当前已测音轨及合法素材。人审需要看到关键信息的前中后，不使用未完成的 #481/#482 主线假设。
- **P0 #291/#320 → Q10/Q12**：实际中英文录音、读音词表、经过授权的回听/ASR结果。缺音源/授权记 NEEDS_OWNER_ACTION 或 BLOCKED；不能用无音诊断作声音通过。
- **P1 #173/#292/#293 → Q06/Q07/Q09**：引擎按题材试3类、实际可开产物并被现有M5消费；#481/#482需先独立整合，真实Remotion/Manim/HyperFrames与本地合法工具环境需重新核证。断开外层Easel宿主/无效工具后不损失关键产能的消融才是是否保留判断。
- **P1 #294/#199 → Q12/Q13**：同一最终成片指纹，打开真实编辑器、手机/横屏/字幕/听感、具名审阅、本人发布才记真实URL。#319合成恢复/#311精准重渲保留现有事务规则；不直接改状态关闭旧票。
- **P2 #290/#295/#199 → Q14**：同一事实分别制作技术深读、1024工作任务，再选一个不同题材；至少三类小范围实测比较实际制作耗时、作者返工与读者正确复述。已有真实反馈在后续镜头/文案中生效才记。不要以单个样片、总粉丝、CI或安装数声称全部完成。

本轮仓内状态应只表示实际达到的实现/测试层，不把未合PR、离线纯色诊断、作者旧截图或未播放平台写成真实成片。若工程缺口收口而剩声音授权、现场拍摄、原生编辑器、具名审核和运营数据，只移交具体项，不继续扩建架构。



### 5.8 三类真实题材复验与下一轮最小整改（2026-12-27）

不是用三个模板的 MP4 当三种内容。基于前轮候选 #483 `de1d36d2df0e5bf360a7c4685b7f94e17edd5f58`，在隔离 Dot 云中验证三类原创预演；仍不改 protected main、不消费个人 Codex、不登录平台。明确作者立场未确认、人工听审未运行，所有作品只可私下审阅。仓库私有 clone 未取得当前环境授权凭证；通过授权 GitHub 精确文件投影执行现有 M5 阶段，未声称完整项目/原生 resolver/overlay/事务链的端到端通过。

| 题材 | 实际事实/证据 | 视觉与音轨 | 验收边界 |
|---|---|---|---|
| 未来智能：关键词检索/重排机制 | 官方 [Lucene BM25](https://lucene.apache.org/core/10_3_1/core/org/apache/lucene/search/similarities/BM25Similarity.html) 算式；本次自造四份文本，实际分 A≈2.762、B≈1.690，明确短语规则使保留Top2内B3/A0；Top1漏候选不能恢复。独立Decimal复算误差≤4.45e-16。真实toy计算非embedding/CrossEncoder性能。 | 真正原始矢量对象持续、Top2相对变化，第一次发现数值展示不一致/小字幕，改V3 37.25秒横版并提高字幕可读性，原声30.733秒经明确留白（新时钟独立记录）。 | 38秒真实语音/读图间隙输入复现原M5错误80%门；自然音量经独立测量约-18LUFS/-2dBTP。V3非现有Remotion生产成片，未有人耳/真人平台。 |
| 1024：同外观PDF为何不能复制 | 本次自造文字PDF和纯图PDF，真实 `pdftotext 25.03.0` 分别107个非空白字符、0；同一真实图片 `Tesseract 5.5.0 eng --psm 6` 恢复48、36.5、53.5和合计138，三个命令退出0。中文/复杂表未验证。来源为实际用户问题 [Super User](https://superuser.com/questions/1789599/extracting-text-from-pdf)。 | 真实输出逐字重排而非假屏录，实测本地标准旁白10cue/27.767秒，完成语音、字幕、资产、分镜阶段及冻结Easel原生合成；720×1280/30fps，833帧，实际AAC长27.767秒，完整解码。 | 不是正式账号内容/发布，开场真实PDF细节仍需局部特写优化；中文音质、读音不能从机器成功码推断。 |
| 观点：写完代码不等于完成任务 | 本次原创本地Python规则：订单满100元免8元运费（虚构业务样例、真实代码运行）。旧120→120通过、100→108失败；改 > 为 >= 后120→120、100→100均通过，99→107负对照。 | 在相同订单结算对象上保留位置、替换边界输入和条件表达式、展示真实结果，原创新作而非用户经历。标准本地旁白11cue/33.4秒；实际M5阶段→固定Easel原生诊断1080×1920/30fps，1002帧，AAC同33.4秒，完整解码。 | 明确观点由作者待审。没有用户真人A-roll、原生平台和真实听审。 |

**具体改动（真正由新样本驱动）：**
1. 隐式单镜也是导演意图：PDF十cue中已有 `visual_focus` 与 `variation`，旧 `storyboard_adapter.build_shots` 转换为隐式单镜后十项focus全空。保留已有字段的实际消费，不能只在文档声称分镜带导演信息。新同稿十项保持原样，其他题材同样复用；显式多镜和权利门不改。
2. 本地 `existing` 语音入口旧只在 receipt 有 `sha256` 时检查，删除真实PDF音轨receipt的SHA后仍实跑导入成功。候选缺失/错误SHA拒绝、绑定源receipt字节；显式标准口播诊断/临时试听身份保留，不由导入提升为本人声音或生产就绪。历史正确的音轨receipt须提供实际字节摘要，不能伪造旧证明。
3. 技术长镜有真实读图停顿：38s RAG源实际语音cue总长29.9s（覆盖0.787），旧字幕门直接拒绝。不是删0.8门或伪造语音区间；仅当当前项目内PCM16 WAV与receipt SHA一致、实际总样本数匹配、未覆盖区间所有声道逐样本为零（边界最多1ms量化不确定）时保留该真实coverage并单列可核空白。该例实际7个空白共8099ms；合格仅为字幕技术可解释性，真人仍需确认内容密度与停顿；非零、未核、旧SHA、链接继续阻断。
4. 动效引擎不能盲用。真实Remotion CLI在Dot环境的Chromium launcher缺少实际二进制（exit127），此前原生浏览器阻断不得绕过。采用本次原创SVG/FFmpeg局部可见状态素材、原有M5分镜与冻结Easel原生合成作为合法诊断；未把这些说成Remotion/HyperFrames通过，不新建生产引擎。
5. 标准中文本地语音研究采用 [K2-FSA Sherpa-ONNX](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/vits.html) 1.12.33 CPU及 [MyShell MeloTTS-Chinese](https://huggingface.co/myshell-ai/MeloTTS-Chinese) 明示MIT模型：官方转换 [release asset](https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-melo-tts-zh_en.tar.bz2) 167218472字节，SHA256 `826530766943389dad1512371db97997f51676922039268178105d79b5db8217`；模型ONNX `bf30582eb1b012250a35b1a4a80e7dfbcf8485e7bb9de0d95efbbeef0e4ad86d`。独立隔离下载、验证，不上传文案和音频、不克隆声音、不扣费、不将权重纳入Git。不新增默认provider，不因本地模型能发声就宣称可公开制作。按原文每cue生成、保留原PCM、0..1帧严格量化尾白+现实停顿、音频/逐cue文本和字节SHA、真实时长，然后调用现有 `existing` 入口；音量不足采用新派生增益/测量保持样本数（PDF从-30.81至-20.81LUFS，源峰值-2.63dBTP；意见同样+10dB至约-20.54）。完整音频物理属性不是听感，人耳工具不可用。本地 Whisper tiny multilingual 量化试验有实际严重误识、包括数字与术语；不能确认错误究竟来自ASR、TTS或两者，不宣称通过发音或自然度。下一轮先本人逐cue听审；利用原 `m5_pronunciation` 词表，将需纠正词的原句/候选读音/重新生成后的音频SHA分别登记，并对同一句做独立复核，不为了弱ASR分数改变事实。当前不把不合格模型并入正式路线、不下载第二套音色。
6. 普通音效原来只消费绝对 `at`，真实时钟变更测试中B从1秒移到2秒，旧at=1.2仍落入A；未知cue字段被忽略、NaN直到更后面才拦。候选保留历史明确绝对秒（不会假称跟随），可选互斥 `cue_id + offset_s` 由现有M5按当前真实发声cue而非静音延长视觉槽解析并绑定同一时钟摘要；实际B+.2从1.2→2.2，15类互斥/非法/未知/非有限/越界值拒绝，权利及审批不变。三条样片无音效，不声称艺术听感或外部编辑器手改绕过皆解决；直接候选assembler仍须与当前正式M5权威回执整体验证。
7. 单行双语优先但不硬挤成小字。实际360px及横屏720/844px查看后，采用中文重点+短英语的候选屏显字幕，保留完整口播原文和独立SRT给审阅；复杂技术保留较大双行或独立字幕轨。若沉淀为模板应继续用 #482 的可读性候选并由真实设备/人审决定，而非降字号通过。

| 14维 | 三题材实际验收状态 |
|---|---|
| Q01–Q02 | 主题与原创实验已真实准备、事实可复核；用户选题价值及作者Grill意见待本人，非正式发布稿。 |
| Q03–Q04 | 可解释内容结构与实际动效焦点/时码接入；不是只做空壳。观点真实性、叙事冷审与人类理解反馈还需验。 |
| Q05–Q06 | 本次AI生成语音/原创图解，真实PDF/输出/代码单独证据。无假屏录、无真人授权A-roll，不计真人表演或第一次真实账号。 |
| Q07–Q09 | 三个不同题材的实际局部视检、完整媒体解码和测量时钟；不以一两个漂亮关键帧判正式审美。原生Remotion/其他引擎仍BLOCKED。 |
| Q10–Q12 | 通用离线音源、实际音轨时长/增益/字幕物理检查已执行。实际ASR有错识，真人音色/读音/情绪、全部字幕阅读压力不能通过；无BGM/SFX的三条预演不证明音乐/音效质量。 |
| Q13–Q14 | 三个本地审阅候选，仅OWNER_REVIEW；无真实原生账号编辑器、发布、24h/72h/7d或实际用户反馈。未取得质量/运营验证，不能声称稳定出头部专业作品。 |

三题材各自复用同一主链，继续用 #290/#294/#291/#320 原任务树。后续优先真人听审与语言/技术术语、语义视觉节奏、真实平台交付；能以已有机制完成就不堆工具。

本轮定向测试回执：实际隔离源码投影的新增导演focus、当前语音摘要/试听标志、静音低占比3个测试；独立真实M5 facade导入现有语音4个既有测试；实际M5 media_use→storyboard cue锚定新增3+历史绝对秒1，共11个相关测试函数通过（不同于全仓、上一轮19项不能相加），另独立15类SFX负例。三题材均使用同一阶段函数；本轮正式生产/人耳/平台验收未完成。

### 5.9 复验：为什么能合成，观众却仍看不清（#290、#294）

此增量接在 #483 → #484 上，不代表 main 已有该能力，也不合并平行的 #481/#482。冻结 Easel 为 bb3c8ff0；研究了上游更新，不升级生产 pin。归因中的“接入”是已测的 M5 镜头时钟，而非关闭或更换整套 Easel。

**实际故障与最小修复。** 主输入的六句 RAG 讲解均已有英文字幕字段，#484 字幕阶段却只读 `caption`。离线实跑生成六条只有中文的默认字幕；文案声明双语、画面有英文术语都不能抵充真正双语。#423 已有作者提供的成对字段，复用其语义，不引入翻译服务、第二套字幕时钟或新工作流：

1. 在逐句脚本中给出已审 `caption_zh`、`caption_en`、`caption`（两者用 ` / ` 连接）；个别句只需一个语言时注明具体 `caption_exception`。没有多语声明的历史脚本保持原样。只声明英文、同时缺两种语言、时间不匹配等一律不能静默导出。
2. `make_content run → produce_video → M5.stage_subtitles → stage_storyboard → 固定Easel原生合成`。默认轨烧进画面；独立 `zh.srt/en.srt` 按真实发声时钟保存在项目而不是宣称已嵌入 MP4、已上传或能在任何平台切换。哪些平台能用独立字幕要分别核验。
3. `video_deliver pack/status/dispatch` 共用既有包关系检查，有多语声明时复算当前文本、语音摘要、实际 WAV 时长、cue ID/顺序、每轨实际字节和单语例外，写便携 `project://` 引用。改文本、旧音轨、手改回执摘要不能冒充现版本。保留 #484 已验证 PCM16 真零间隙、既有事务恢复、原有具名审核、费用及最终画面验收，不以字幕门替代任何一项。
4. **阅读与内容是另一项验收。** 同一原创声音、同一原始素材实验，A/C（旧时钟）11.850s、B/D（修复时钟）13.250s；增加的是 1.4s 原有读图停顿，不是多说了话。技术焦点描边使读者更易找到在算哪一条规则，但压暗源词使读者难以复核为何加分。两位不同上下文机器审阅者分别更偏好保留源词版与带焦点长结尾版；不是人类盲审或审美通过。390px 宽渲染对照的原底部亮笔画约 5px；字号参数不替代实际手机检查。
5. 下一轮创作采用“原词与依据就地同焦，算式结束再揭总分”的单镜头，而不是套用 RAG 版式；原片和后续 1024 PDF 竖版分开复核。短双语字幕是**摘要**，不等于完整独立逐字译稿。保留字幕原稿，防止为了“塞进一行”而牺牲关键信息。先问观看者能否指出证据，再问偏好；长片最后才出现的反例不能拿去考只看片段的人。

**验收命令：** `python -m unittest discover -s tests -p test_reviewed_caption_lanes.py -v`（项目正常 Python 路径需含 `src`）。八项定向测试含正反例与交付包复验；机器测试不是创作效果或人耳验收。未获生产意图、作者观点与具名审核的研究输入经日常入口仍以 `PRODUCTION_GATES_BLOCKED: intent` 停止，诊断不能借道发片。

**证据来源和方案取舍：** 直接读取 Matt 固定 255351f0 的 Skill 文件，按研究、诊断、架构、规格和红绿验收手工执行相应步骤；不是声称宿主原生加载。比较 (A) 在字幕已有接口复用 #423 的稿件字段、(B) 在平台打包或 Easel 末端重新翻译；选择 A，因为 B 会创造未经审核的第二份内容且无法找回稿件身份。本切片最小交付是能否留住已写下的字幕，不是“翻译得对”或“本地/真实交付全通”。回滚限此增量，退回 #484；历史作品和 pin 不动。语义焦点方向参考 [Bostock 的算法可视化实作](https://bost.ocks.org/mike/algorithms/) 与 [MIT OCW 合并排序黑板示范](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-fall-2011/resources/lecture-3-insertion-sort-merge-sort/)，只借用可比较的对象/动作，未在素材包放入他人音视频。

**独立评审后补足的限制（本切片）：**
- 默认画面摘要与完整旁白分开。若需完整中文与英文轨，声明 `caption_transcript_source: zh_narration`，每句另有完整人工提供或待作者审核的 `caption_transcript_en`；中文直接复用实际口播 `narration`，完整轨与默认的精短双语屏显互不替代。程序可证明字段、时间、文件与当前版本，不能认定翻译忠实或人已听过。未显式提供完整源稿的国/英轨在回执标明只是 `AUTHORED_DISPLAY_TEXT`。
- 旧语言轨只在上版阶段回执证明拥有该文件且字节匹配时可归档，手改或未知来源的轨不处理。时间直接复用现有分镜校验，冲突的语音 end 或 segment_id 不再被接受。
- 正式成片身份绑定当前字幕回执/各轨摘要；本次打包不批准任何内容。即使 MP4 未变，外轨或源稿变化都不能继承已有批准。与现有具名审核关系重算；带片头/片尾的最终版若未获得独立轨的正确最终时钟，明确标注为主节目轨并禁止按完整外轨交付，不猜时移。真实平台、人耳及授权未验。正式制作前仍须签预研、完成作者 Grill 和文案/素材核验。
- 两题材的作者未审核演示：RAG 37.300s/1119 帧（真实语音 37.250s），PDF 27.767s/833 帧。冻结合成器与 M5 现有阶段实跑；所有默认双语 SRT 均在完整译稿校正后复验字节未变，完整中/英轨是配套审阅文件，不冒充媒体内可切换语言，未发布。单/双语、手工轨保护、过期成片版本、片头时钟等15个定向测试通过（包括WAV头声称时长但PCM实际截断的负例）；CI与具名评价必须另行核验。

## 2026-12-27 创作与视觉审查收口

参见[以真实公开创作样本为依据的专项审查](../reports/audits/video-creative-quality-2026-12-27.md)。既有 `rag_flow` 原生模板按已审 `nodes/focus_notes/focus_weights` 维持状态图位置，并按帧推进当前关系，不要求所有技术解释使用同一模板。字幕优先单行可读字号，阅读压力进入现有回执与具名审核；逐镜早/中/晚保持真实画幅，缺证不通过。保持现有审批和平台边界。


### 5.11 统一候选的跨阶段门禁（并非 main 合入）

本次按同一 main 1c6f6539 上六条未合 Draft 树结合已有 #481、#482、#483→484→486、#485、#487→488→489、#490；逐个保留源资产、纸/项目证据、独立字幕、声音身份及现有状态门，不能把先前不同 SHA 的绿数字相加。

- Subtitle stage 合并读速估计、默认 SRT、双语与完整侧轨的权威重算；旧回执须重建。合成依赖 caption_units/pressure 仍在；实际字体与单物理行需逐平台看。
- 隐式镜头 variation 和实际作者 A/B 计划共同进入同一实际时钟；M5 保留完整内容槽，而不是每槽强制重新生成。指定衍生缺物件则停，不能猜出批准。现有 motion=none 路径和显式运行时预检仍有效。
- 素材同一已知预览指纹/来源不能仅改标签、文件名或 ID 获得分发权；现有具名权利记录用当前 asset_sha256、distribution_authorized 与 review_evidence_sha256 明确授权，展示不升级实证资格。真实本人声/正式素材审核、视频平台和人工发布分别待验。
- HyperFrames media-use 双 opt-out 固定，不能据之声称所有认证/环境均无网络；不改 Easel / 渲染版本锁。

原型/本地合成对照、合并后定向回归、完整CI、作者视听和平台验收分别留证。

- 已有具名审核检查共享图文 is_named_human 的既有拒绝AI/系统名规则；本地预览来源的媒体获显示权后仍不得计入真实素材秒数。ANIMATE 最终分镜复核实际容器、视频流和正时长；静图改名mp4不通过。新发现数字人 no/no 与显式生成参数相冲突时先停止，当前意图与选择绑定缓存，越界回执不读。仅拒绝性权限，不开放新的供应商或账单。

### 5.12 素材需求与采集交接

在选材阶段为每个节拍写 `script/material-needs.json`（`contentops.material-needs/v1`）。每项有 `beat_id`、`material_need`（`direct_observation`、`explanation` 或 `decoration`）和现有视觉路线名 `expected_evidence`。直接观察项写入清单中的 `asset_id`。M5 素材阶段先核对文件和权利，再验证直接观察项。已有正式脚本时，计划的节拍 ID 与当前 `visual_shots[].shot_id`（旧稿为 `lines[].id`）逐一对应，直接观察的资产与之匹配。源码或运行输出需注明条件和可支持的结论；示意、stock 和预览素材没有实证资格。实际时槽和 claim 绑定仍由分镜校验，并由审片人复查。示例见 [FIFO v4 需求单](../projects/e2e-fi-fifo-evidence/script/material-needs.json)。

`recording_plan.py` 写的是给拍摄者的分镜简报。文档观察用 `route: document`，并标明 `asset_id`，供拍摄者保留来源、条件和原值。终端采集入口要求另一份可执行计划，含当前场景检查、具名批准和明确 argv。写执行文件前须核对目标项目 ID 与当前账号是否允许录屏。真人录屏经接收、裁剪去敏、具名权利审核及派生登记后才可上屏。未来智能采用允许的文档或静态工程证据；1024 的实操证据需按账号规则取得。
