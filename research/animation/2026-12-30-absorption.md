---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-30
---

# 未来智能 FIFO 与 1024 剪辑实测吸收回路

样片采用原创单处理位 FIFO 示例。30 秒主片版本为 `x-superplay-future-intelligence-fifo-v2-timeline-2026-12-30.mp4`，SHA-256 为 `25236ee1704b720b4af77f9be68a87f4ee4962493699686707508c0e13c0b71c`。本地交付目录保留无日期文件名的源版本与日期根目录副本，二者逐字节相同。成片为 1080 × 1920、30 fps、900 帧、30.000 秒、H.264 + AAC，使用本地 Microsoft Huihui Desktop 合成旁白、烧录简中字幕。

同引擎 18 秒 A/B 使用相同口播、字幕时钟、色板、布局元素和帧数。重新取景版在 4.200、8.333、12.600 秒发生硬重构图。三个边界的画布相邻帧亮度差均值分别为 13.2412 / 19.0860 / 15.5907，持续版分别为 5.0775 / 4.8948 / 0.0000（8-bit 灰度均值，字幕和进度条在采样区外）。三个差值来自实际解码，适合确认变化幅度，观众理解与偏好仍待人审。主片约 9–12 秒让一号离场、二号接手，约 14–22 秒以同一到达线说明二号等待从 3 秒变为 5 秒，末帧保留结论。

1024 主推 `x-superplay-1024-edit-continuity-v4.1-tagged-2026-12-30.mp4`（SHA-256 `6fe98781df35e1abcfc74d34907343386b2a82608fd0dc43204ed26ade83e377`），25.433 秒、763 帧，1080 × 1920、30 fps，Kangkang 合成旁白及句级烧录字幕，另附 SRT。v1 为 40.567 秒，最长静音 1.077 秒；v2 至 v4.1 最长静音为 0.674 秒（同一 -40 dB/0.30 秒门槛）。v3 起用单调源时钟推进，在 11.23–16.00 秒展示切前、切后两张证据帧，16.00–19.63 秒展示二号交接。v4 修正两处单帧缩放复位，v4.1 仅补色彩标记，双流解码哈希与 v4 相同。画面来自原创导出及原创包装，参考帧留在本地。[完整对标与复验](2026-12-30-neon-benchmark.md)

## 候选吸收条目

| ID | 类型 | 证据 | 落点文件 | 拟改动 | 验证命令 | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| FI-01 | MECHANISM | 18 秒 A/B 三处边界，同音轨、固定版式元素下持续版亮度跳变较小。30 秒版 09–12 秒保留二号及处理位。 | `docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md` | 记录同段锚点、前后状态和下一焦点，章节切换另交代。 | `ffmpeg -vf "select='between(n,125,126)'" -fps_mode passthrough`，并在目标 MP4 复看。 | ABSORBED |
| FI-02 | PROMPT_CONSTRAINT | 30 秒版 09–12 秒的任务交接与 14–22 秒的共享到达线均可在静音画面定位。 | `config/accounts/prompts/x-superplay-future-intelligence.prompt.md` | 在现有 `storyboard.visual` 写明对象、可见状态和焦点，添加静音复看。 | `python scripts/check_account_dna.py --json` | ABSORBED |
| FI-03 | CONFIG | 需要用统一清单记录对象是否延续、状态是否可见、首次静音能否理解。 | `config/accounts/x-superplay-future-intelligence.json` | 仅未来智能声明 `visual.motion.continuity_review`，保留各账号当前路由。 | `python tests/test_account_dna.py` | ABSORBED |
| FI-04 | SCRIPT | 红测中缺项和提示缺章曾被检查器忽略。 | `scripts/check_account_dna.py` | 检查显式声明的连续性条目及同账号提示章节。该检查用于作者指南静态校验。 | `python scripts/check_account_dna.py --json` | ABSORBED |
| FI-05 | TEST | 新增两项定向红测均复现缺口，修复后通过。 | `tests/test_account_dna.py` | 覆盖缺少静音检查、缺少提示章节、未来智能实际配置及 1024 未选择该配置。 | `python tests/test_account_dna.py` | ABSORBED |
| FI-06 | DOC | 360 像素宽抽帧发现时间轴刻度和图例偏小，v2 加大文字并增加共享到达线。 | `docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md` | 固定静音顺序和手机尺寸复核步骤。 | 在最终编码上抽取 1.5、10.9、14.4、21.0、29.97 秒，缩到 360 × 640 查看。 | ABSORBED |
| FI-07 | MECHANISM | 旧版单词事件的末组记录 7.578 秒，晚于匹配 WAV 的 6.693 秒时长。显式 16 kHz 对照的事件校准仍有偏差。 | #550 T5，既有 ASS writer 或原生字幕层 | 先绑定实际音轨、字幕原文及可靠词级时码，再试验少量关键字。 | 逐词时码回归、解码同一音轨、关键字前中后逐帧复看。 | OWNER_DECISION |
| FI-08 | MECHANISM | 本轮 Remotion 样片来自隔离 composition，目标工作树缺冻结 Easel 本地运行时。 | ADR-023、#464 | 用相同证据、字幕和旁白做冻结 Easel 的消费测试和指定基准。 | ADR-023 B1–B11。 | NOT_RUN |
| FI-09 | DOC | 尚未获得真人首次盲看及发布后同龄数据。 | #550 T4/T6、现行人工指标入口 | 先记录理解与返工，再用一个变量检验真实数据。 | 在已授权数据上用 `editorial_experiments.py review`，另存具名人工验收。 | NOT_RUN |
| FI-10 | PROMPT_CONSTRAINT | [Neon v2 对标](2026-12-30-neon-benchmark.md) 12.75–13.50 与 27.75–28.50 秒出现叠字，v3 绑定 5 条实长提示和独立字幕。 | `config/accounts/prompts/x-superplay-future-intelligence.prompt.md`、`docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md` | 同区文字依次退场，实测 PCM、字幕、动作共享时钟。 | 检查 v3 的 8.10、13.07、18.37 秒前后及独立字幕时码；`python scripts/check_account_dna.py --json`。 | ABSORBED |
| X-01 | MECHANISM | 1024 v1 09.57–15.67 秒和 21.30–27.17 秒对齐两版回放，数字用相同裁切采样。 | `docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md` | 说明两版同源、共同源时码、标明测量范围，裁切留上下文。 | 两源文件相同解码音轨哈希；复验三个边界的同一裁切。 | ABSORBED |
| X-02 | PROMPT_CONSTRAINT | 1024 v1 开场至末尾保留 A/B 空间关系；v2 补焦点与切前、切后。 | `config/accounts/prompts/x-superplay-1024.prompt.md` | 保留角色、坐标参照和复看说明，手机宽度复查最密帧。 | `python scripts/check_account_dna.py --json`，360px 抽查交接。 | ABSORBED |
| X-03 | CONFIG | 同样剪辑边界三处读数分别为 13.24/5.08、19.09/4.89、15.59/0.00。 | `config/accounts/x-superplay-1024.json` | 复用 `visual.motion.continuity_review`，显式核对对象、可见状态、静音回看。 | `python tests/test_account_dna.py` | ABSORBED |
| X-04 | TEST | 改动前 `test_both_video_accounts_declare_continuity_review` 在 1024 上失败，补齐后通过；移除提示标题的负向夹具继续生效。 | `tests/test_account_dna.py`，复用 `scripts/check_account_dna.py` | 将双账号实测约束纳入现有测试，用单变量夹具核验缺章。 | `python tests/test_account_dna.py` | ABSORBED |
| X-05 | SCRIPT | 隔离 Spike 复算出三处亮度差及相同的源声轨哈希。亮度差也会受正常动画和大面积闪白影响。 | `scripts/qc_visual.py` 候选 | 先验证对照方法和误报再决定是否转为可选诊断。 | #550 T4 盲看＋静态、正常运动和重构图三类输入。 | OWNER_DECISION |
| X-06 | DOC | 片子证明了本地剪辑导出的差异，用户实操、成本与真实观看效果没有证据。 | [#552](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/552)、[#295](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/295) | 用真实已审项目复跑，记录蓝图写作、返工耗时与首次观看时码。 | 具名时间表、样片摘要、现有预研及回执。 | NOT_RUN |
| MB-01 | SCRIPT / TEST / DOC | [双账号机器对标报告](2026-12-30-machine-benchmark.md) 实测 `fi_v2` 为 `yuvj420p`/`pc`/`bt470bg`，`fi_v3` 与 `1024 v1/v2` 缺 `color_primaries`/`color_transfer`，标杆均具完整 BT.709 限幅三元组。 | `scripts/qc_video.py`、`tests/test_qc_verdict.py`、`docs/QUALITY-STANDARD.md`（及 `.zh-CN.md`） | 新增 `color_metadata_check` 拦截全范围并诊断三元组完整性。 | `python tests/test_qc_verdict.py` | ABSORBED |
| MB-02 | SCRIPT / TEST / DOC | 仓内 3 个动画标准化转码脚本仅传 `-color_range tv`，漏写 BT.709 三元组参数。 | `scripts/animation_render.py`、`scripts/manim_render.py`、`scripts/motion_canvas_adapter.py`、`tests/test_animation_backend.py`、`docs/PRD-ANIMATION-SKILLS-INTEGRATION.md`（及 `.en.md`） | `_normalize()` 统一补齐 `-colorspace bt709 -color_primaries bt709 -color_trc bt709`。 | `python tests/test_animation_backend.py` | ABSORBED |
| MB-03 | CONFIG / PROMPT_CONSTRAINT / TEST | 未来智能 v3 前 8 秒下半屏留白 ~55%、右缘贴近抖音遮挡区、末段静止 5.8s、4 处等长 0.83s 死寂静音。 | `config/accounts/x-superplay-future-intelligence.json`、`config/accounts/prompts/x-superplay-future-intelligence.prompt.md`、`tests/test_account_dna.py` | 写入 9:16 垂直构图均衡、右缘安全边距、≤3s 静止、去机械等长静音及 BT.709 三元组约束。 | `python scripts/check_account_dna.py --json`、`python tests/test_account_dna.py` | ABSORBED |
| MB-04 | CONFIG / PROMPT_CONSTRAINT / TEST | 1024 v2 09.50s/17.50s 内嵌标签碰撞遮挡、A/B 纵移在 360px 仅 ~12–15px 难一眼分辨、末段静止 3.0s、全片 25.43s 低于 30s 底线。 | `config/accounts/x-superplay-1024.json`、`config/accounts/prompts/x-superplay-1024.prompt.md`、`tests/test_account_dna.py` | 写入 360px 对比基准线/位移标注、内嵌片段零遮挡、≥30s 质检底线及 BT.709 约束。 | `python scripts/check_account_dna.py --json`、`python tests/test_account_dna.py` | ABSORBED |
| MB-05 | DOC | 双账号机器对标沉淀 4 项可复验底线并需跨账号留档。 | `docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md`、`research/animation/2026-12-30-machine-benchmark.md` | 补齐主架构文档的连续机制段复核细则与完整双账号对标报告。 | `python scripts/dev_check.py` | ABSORBED |
| MB-06 | MECHANISM | 隔离 Remotion 样片与 M5 / 冻结 Easel 未合流，整片引擎取舍待拍板。 | `#550 T4`、`#464`、`docs/adr/ADR-023-compositor-policy.md` | 具名静音/有声盲看后决定主引擎路线。 | 具名盲看 + `ADR-023` B1–B11 | OWNER_DECISION |
| MB-07 | MECHANISM | 2026-12-31 Round 9：用户批准后 `<hl>` 已接入 shot spec `caption_events`（`spans` + 每事件 `highlight_color`），Pillow / HyperFrames / Remotion 三个 shot-spec 适配器渲染，DNA `highlight_rendering` 改为 `RENDERED_SHOT_SPEC`；1024 成片实渲并 360px 复核（[T5 证据](2026-12-30-t5-caption-evidence.md)、[Round 9](2026-12-31-round9-retest-report.md)）。Easel ASS 烧录仍为单一均匀样式，真机听审 `NOT_RUN`。 | `#550 T5`、`#292` | 拍板采用句内 authored-ASS 着色还是主引擎原生字幕层。 | `python tests/test_engine_registry.py`；Round 9 两条 1024 高亮成片与对照 | ABSORBED |
| MB-08 | CONFIG / MECHANISM | SAPI 机械音（LRA 2.2–2.6 LU）是两片“AI 味”最大来源。 | `#291`、`#320`、`#552` | 拍板下一条正式验收片使用本人实录或授权声轨。 | 本人实录/授权声轨 + 听审回执 | OWNER_DECISION |
| MB-09 | MECHANISM | 两账号下一条真实选题（含 1024 ≥70% 外部工具真实裁切录屏）尚未走 `precopy-research` + `creator-grill` + M5 主链。 | `#295`、`#552`、`#199` | 端到端实跑首条真实业务/工程选题。 | `python scripts/make_content.py run` + `qc_video.py` PASS | NOT_RUN |
| MB-10 | DOC | 双账号封面、B 站 16:9 原生重排、小红书 3:4 封面、平台转码及发布后同龄指标均未执行。 | `#199`、`#290`、`#550 T6` | 补齐原生包装并在真实发布后回收同龄数据。 | 公开 URL 登记 + `editorial_experiments.py review` | NOT_RUN |
| MB-11 | SCRIPT / TEST / DOC | `scripts/assemble_easel.py` 本地字幕烧录 pass 未传 BT.709 限幅三元组与 H.264 VUI，红测对 untagged 与 `yuvj420p/pc` 输入无法输出 `BT709_LIMITED_COMPLETE`。 | `scripts/assemble_easel.py`、`tests/test_windows_paths.py`、`docs/PRD-EASEL-V030-FOUNDATION.md`（及 `.en.md`） | 字幕烧录重编码补齐 `yuv420p` + BT.709 限幅三元组与 `h264_metadata` VUI，新增真实 FFmpeg 回归测试。 | `python tests/test_windows_paths.py` | ABSORBED |
| MB-12 | PROMPT_CONSTRAINT / DOC | 联系表目视复查发现 `1024 v4.1` 停帧 3.2s/4.0s 且 Cue 4 未画 ROI 采样框；`fi_v3` 重复叠印 `单处理位调度示意`、高亮边框紧贴/轻切“秒”字。 | `config/accounts/prompts/x-superplay-1024.prompt.md`、`config/accounts/prompts/x-superplay-future-intelligence.prompt.md`、`docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md` | 写入 ROI 框显式标注、停帧 ≤2.5s、去重卡片内外重复小标题及高亮框内边距约束。 | `python scripts/check_account_dna.py --json; python tests/test_account_dna.py` | ABSORBED |
| X-07 | MECHANISM | v2 的 2.73、6.87、11.23、16.00、19.63 秒源时钟重设；v3 源帧段起点依次为 40、122、246、377、379、488。两版解码音轨哈希一致。 | `config/accounts/prompts/x-superplay-1024.prompt.md` 已声明对齐源时码与明确复看，`docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md` 已描述同源时钟。 | 在可按源顺序讲清的实测段保持连续源时码；逐帧读证据可短暂停住并给显式标签。 | 最终 MP4 在 2.77、8.27、10.50、11.27、12.67、17.80、24.73 秒抽帧，360px 与摘要匹配。 | ABSORBED |
| X-08 | MECHANISM | v3 的第 337、589 帧复位；v4 两个证据窗在这两处的区域灰度差从 8–9 级降到 0.005 以下。v4.1 只补 VUI，解码视频、音轨及 SRT 摘要分别与 v4 一致。 | `docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md` 与既有 `qc_video.py` 色彩项。 | 比较片保留参照，只有解释局部细节时改变取景。对交付文件实际复查色彩三元组。 | 原 MP4 相邻帧比对与 `ffprobe`；诊断 `qc_video.py` 色彩项 `BT709_LIMITED_COMPLETE`。 | ABSORBED |

## 做得不好 / 需要改进

| 现象 | 证据 | 根因 | 改进方向 | 建议成票或落点 |
| --- | --- | --- | --- | --- |
| 初稿密集图例和时间刻度偏小。 | 360 像素宽抽帧，约 21 秒两组时间条下方需要凝视。 | 初稿习惯按 1080 像素设计字体。 | v2 加大图例与刻度，用一条对齐线表达相同到达时间。 | 已在本地最终版修正，实际手机仍待人工复核；FI-06。 |
| 未来智能 v3 存在重复小标题与高亮框贴边切字，且仍缺完整 BT.709 VUI。 | 05.50s/08.02s 卡片内外两次出现 `单处理位调度示意`；21.00–25.30s “二号等 3/5 秒”高亮框紧贴/轻切“秒”字；`color_primaries/transfer` 为 null。 | 组件内外文案未去重、结论框未留右内边距、隔离脚本未传完整 VUI 参数。 | 已将去重、高亮框内边距与主链字幕烧录 BT.709 VUI 吸收至提示词与 `assemble_easel.py`。 | MB-11 / MB-12、#292。 |
| 1024 v4.1 消除了硬切跳动，但证据停帧拉长到 3.2s/4.0s 且 Cue 4 缺 ROI 采样框、内嵌源片文字持续碰撞。 | 5fps 测得 12.6–15.8s（3.2s）与 21.2–25.2s（4.0s）静止，活跃帧降至 31.7%；05.50–25.35s `任务 01/02/03` 盖住槽位字；Cue 4 未画 ROI 框。 | 取消硬跳后未给停帧加视线扫描引导；复用旧 18s 源片槽位重叠未修。 | 已将 ROI 框标注与停帧上限吸收至提示词；下一轮真实外部选题彻底替代内部源片。 | MB-12、#550 / #292 / #552。 |
| 旧候选对照只改变重构图的有无，对观众理解的影响未知。 | 同一旁白、脚本和动效，4.2 / 8.333 / 12.6 秒的像素变化有差；没有真人回答理解问题。 | 工程动作可测，观众是否迷失需要真实反馈。 | 保持同一画面信息，用随机顺序先静音看，再听带旁白版。 | #550 T4，具名记时间码及答案。 |
| 合成旁白尚未做真人听感复核。 | 音轨分四个 cue 本地合成，最终 AAC 完整解码。 | 本轮没有录入作者本人声音和具名回听结论。 | 用真实声轨复跑时保留语义锚点，重新按当前声音节拍对齐。 | #291 与现有发音审阅；保留 v2 做交付对照。 |
| 自动逐词高亮的时钟不足以安全使用。 | 同文字的合成事件最后一个词超出相同摘要音频的时长；16 kHz 对照无法为当前 PCM 提供精确词对齐。 | 合成事件时基与导出 PCM 的落点存在偏差，不能直接换算为 ASS 时间。 | 现版使用句级字幕及图内焦点，可靠词级时码单独验证。 | #550 T5 与 FI-07。 |
| 样片阶段没有走现有 M5 / Easel 生产合成。 | 独立 Remotion 4.0.551 成片、FFmpeg 封装和完整解码，未取得冻结 Easel 消费回执。 | 这轮用同一引擎隔离画面因素，当前工作树无可用冻结 Easel 运行时。 | 接回主线前单独核对音画时钟、整段长度、末态和审片绑定。 | #464 / ADR-023 与 FI-08。 |
| 1024 v1 旁白有卡顿感，读数出现后停住太久。 | 15.67–21.30 秒主要展示定帧；片内若干间隔约 0.9 秒，门槛 -40 dB/0.30 秒。 | SAPI 句间和 WAV 尾静音与剪辑留白叠加。 | v2 缩减口播、修剪首末静音，将原片切点前后帧显式交替。 | #550 本地 v2；正式真人听审 #291。 |
| v2 末态仍可能显得拖。 | 画面裁切 `902:1230:73:355` 缩到 180 × 246 灰度，逐帧对该段首帧，阈值 0.25 级。最长低变化段由 v1 15.73–21.30 的 5.57 秒缩至 v2 22.40–25.00 的 2.60 秒。 | v2 将最久的停留移到总结，留时间追到末态。 | 盲审时核对结尾能否更早收住，避免为了清除停留给静态证据加无意义运动。 | #550 T4。 |
| 1024 v1 对照小窗字偏小，数字与时钟容易看成当前统计。 | 360px 抽帧 15.73、24.63、39.97 秒，任务编号可认，右边状态字偏小，末段仍显示切点读数。 | 上下同屏分摊画幅，统计标志挂在当前回放旁。 | v2 只在读数段显示数字、单位和帧前后标签；真机盲看时复核局部小字。 | X-02、#294。 |
| v2 追踪框错位且片内多次倒跳。 | Neon 在 8.27 秒发现框压标题，10.50、17.80 秒裁切。 | 套框使用近似位置，每段独立设置源起点。 | v3 沿用素材里的黄色二号作为锚点，去掉错位套框，按源时间顺序播出，读数段短暂停住；双窗细字和源素材偶有遮挡留待原生裁切复核。 | X-07 / #294。 |
| 1024 的选题仍是内部剪辑实验，证据未覆盖业务和成本。 | 00:00–00:40 用原创 FIFO 两个导出，正式 QC 对缺脚本与分镜返回 FAIL；无真实业务指标。 | 实验隔离关注剪辑变量；正式生产前置未完成。 | 在 #295、#552 用真实选题、可放行素材和作者原话做一次复跑。 | X-06。 |

## 可复用吸收指令模板

> 以指定账号、成片文件名与 SHA-256 锁定评审对象。读取账号 DNA、分镜提示和 Q01–Q14 定义，抽看授权本地参考和成片，记录真实时码。逐条用 PASS、PARTIAL、FAIL 或 NOT_RUN，写明观察方法。把证据转为候选表，逐项写证据、落点、单一验证动作和状态。可重复、风险低、编入现有入口的机制优先吸收；感受、跨题材外推及引擎决策列 OWNER_DECISION。缺输入或未执行写 NOT_RUN。只把可重现的规范和回归提交当前 Draft PR，媒体及个人素材留本地。

> 请执行视频成片吸收回路：读取 <吸收报告路径> 与成片 <MP4 路径>，按候选吸收表把验证通过的机制与提示词约束写入项目（config/accounts、config/accounts/prompts、docs、scripts、tests），跑测试并开 Draft PR 引用 #550；未验证项标 NOT_RUN，需要我拍板的单列。

## 人工验收清单

- [ ] 打开摘要匹配的成片，手机竖屏观看。先静音看 A/B，记录首次走神或重新找对象的秒数。
- [ ] 复述二号为什么等待、何时接手，以及主片两个对照中二号分别等了多久。
- [ ] 检查 9–12 秒处理位是否有明确交接，14–22 秒是否看出到达时刻相同、前任务处理时间不同。
- [ ] 有声复看，标记口播停顿、发音、字幕阅读时间和画面落点。最低要求是句子和当前动作对应。
- [ ] 记录偏好、理由和返工点，绑定当前文件摘要。人工审片结论进入既有流程。
- [ ] 打开 1024 v4.1。先静音看两版上、下比较，口述黄色二号何时移进处理位。记下切点和回看时间。
- [ ] 在 1024 的数字读数段确认“切前/切后”与源片时码能分辨，数值能与当前回放状态分开；用手机核对行尾和右侧状态。
- [ ] 复看 1024 两版的节奏、字幕断句及合成声。把需要作者重说的句子和选择保留的比较镜头记进人审。

本地复验使用 `ffprobe -v error -count_frames -show_streams -show_format -of json <成片>` 和 `ffmpeg -v error -xerror -i <成片> -map 0:v -map 0:a -f null -`。音轨一致性使用 `ffmpeg -v error -i <成片> -map 0:a -f hash -hash sha256 -`。

## 未来智能 v4 素材轮

交付文件 `x-superplay-future-intelligence-fifo-v4-evidence-2026-12-30.mp4`，SHA-256 `549f3455e8680d20f5e180ba123fb339794a5a7cf0f8f4bb4f60efe93afa3a74`。30.400 秒，1080 × 1920，30 fps，912 帧，H.264 yuv420p BT.709 限幅，AAC 单声道。沿用本地 SAPI 合成声并增补两条复算旁白，简中句级字幕已烧录并附同名外轨。没有 BGM、音效、真人声轨或录屏。对比 v3（25.400 秒），新版让二号留在同一空间、增加真实运行结果节选、收短句间停顿、放大移动端文字并补齐颜色标记。本片由隔离的 Pillow 与 FFmpeg 输出，诊断 QC 的媒体项通过，完整 QC 为 FAIL。

| 时间 | 素材源与权利 | 证据能力 |
| --- | --- | --- |
| 00:00–00:03.42 | 自制等待区与处理位；项目自用创作 | 解释 |
| 00:03.42–00:07.85 | 同一自制队列模型 | 解释处理位一次接一个 |
| 00:07.85–00:12.18 | 同一模型第一次接手和等待 | 解释逻辑时间中的 3 秒 |
| 00:12.18–00:17.18 | 同一模型第二次接手和等待 | 解释逻辑时间中的 5 秒 |
| 00:17.18–00:24.20 | 项目自有 Python 的两次运行输出，00:18.50 与 00:19.63 分别显示两行，按原值排版；`CREATED_BY_OWNER` | 可证明本地队列模型运行结果，不能证明真实推理服务表现。后台队列画面仍为示意。 |
| 00:24.20–00:30.40 | 自制机制回收与结尾 | 解释与示例范围 |

[素材需求单](../../projects/e2e-fi-fifo-evidence/script/material-needs.json)、[资产清单](../../projects/e2e-fi-fifo-evidence/sources/assets.json)和[素材阶段回执](../../projects/e2e-fi-fifo-evidence/receipts/asset-manifest.json)绑定至同一份输出。运行 `python projects/e2e-fi-fifo-evidence/sources/replay_fifo.py` 得到 1→4→3 与 1→6→5；这两个三元组分别为到达、接手、等待。

| ID | 类型 | 证据 | 落点文件 | 改动 | 验证 | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| V4-01 | MECHANISM / SCRIPT / TEST | 实际清单与 M5 素材回执；红测曾放行空缺素材 | `visual_route.py`、`m5_asset_stage.py`、`test_m5_media_use_workflow.py` | 开始生成旁白、动效前核对直接观察项与预期证据路线 | `python tests/test_m5_media_use_workflow.py` 38/38 | ABSORBED |
| V4-02 | SCRIPT / TEST | 终端采集导入错误复现；修复后 DRAFT 明确拒绝 | `scripts/process_utils.py`、`tests/test_windows_subprocess.py` | 恢复终端采集入口依赖的可见控制台启动函数 | `python tests/test_windows_subprocess.py` 48/48；DRAFT dry-run 返回 BLOCKED | ABSORBED |
| V4-03 | CONFIG / PROMPT_CONSTRAINT | v3 与 v4 的 5fps 样本；00:18.50–00:24.20 检查证据文字和单位，实测句间最长 0.472 秒 | 未来智能 DNA 与 prompt；架构 §5.12 | 记录证据来源与边界，按 360px 检查最密帧，约两秒验可见推进，语义停顿从 0.15–0.35 秒开始听审 | `python tests/test_account_dna.py`；360px 终版抽帧、`silencedetect` | ABSORBED |
| V4-04 | DOC / MECHANISM | [M5 预检回执](../../projects/e2e-fi-fifo-evidence/receipts/m5-preflight.json)，冻结 Easel 在当前 worktree 不可用 | #550 T4、#464、#554 S2/S3 | 补可用运行时和经审原片后跑正链；按账号区分文档和录屏 | M5 正链、分镜指纹、QC、人审 | NOT_RUN |
| V4-05 | PROMPT_CONSTRAINT | 1024 原对标仍是内部示意；未来智能的本地文档只证明自身模型 | #555、#557、1024 账号提示 | 复用素材需求计划与证据追踪，实操画面仍由 1024 自有原片提供 | 1024 独立成片验收 | OWNER_DECISION |

### v4 做得不好与改进落点

| 现象 | 证据 | 根因判断 | 改进及落点 |
| --- | --- | --- | --- |
| 整画面更勤更新，主体还会像静态卡片。 | 5fps 全帧最长静止 1.4 秒，图示区域 15.8–30.2 秒有 14.4 秒的低变化段；22 秒后主要换说明。 | 文案与字幕贡献了变动，图内对象已提前到末态。 | 围绕结果显示对应输入、仲裁和新读点，用动作解释关系，见 #292、#556 D01。 |
| 真实内容仍是模型复算，运镜的空间层次弱。 | 00:18.50–00:23.80 确有 1→4→3 / 1→6→5，画布其余部分为自制图。 | 此题缺经授权的推理系统输入和真正运行证据。 | 在 #295/#554 选真实工程案例并记录日志来源、版本与局限，继承同一锚点。 |
| 画面空间和声轨仍需人判断。 | 360px 中次级字比标题小，06–08 秒及收尾有标题和图注竞争。实测音频 -19.0 LUFS、LRA 2.5 LU、-1.3 dBTP，内段 0.32–0.47 秒的若干停顿和片尾 0.85 秒静音。 | 缩小后信息层级过多，SAPI 重音和均质语气仍在。 | #556 D02/D04、#291/#320，真人读稿复测，按实际音轨重做时码。 |
| 仅有逐句中文字幕，声场与交付包装未完成。 | AAC 单轨，片尾没有独立音效、封面、双语或 16:9 原生版。 | 当前验证集中在画布、证据和语义节奏。 | #556 D08–D10，等词级对齐、素材权利和人审后定是否制作。 |
| M5 本次停在预检。 | 冻结 Easel 无可用 runtime，单独素材阶段 PASS；诊断 QC 缺正式脚本、分镜和来源时长。 | 本片是隔离审片输出，工作树缺生产环境和具名输入。 | #464/#554；准备已审脚本、权利和运行时，再跑 storyboard、compose、QC。 |

### v4 人工验收

- [ ] 在 360px 真机先静音看 00:01.55、00:09.30、00:15.10，确认同一二号处在等待区或处理位，复述两次切换的因果。
- [ ] 00:18.50–00:24.20 看源与两行数字，判断何者实际运行、何者是示意。检查右侧 UI 安全区、最小字号和标签的遮挡。
- [ ] 有声复看 00:16.79–00:17.22 与 00:23.84–00:24.31，检查合成口吻、停顿、字幕退场和局部内容空档。
- [ ] 记录是否在 00:12.15 对照切换和 00:24.15 总结切换重新找对象；决定正式案例和真人声源。

### v4.2 主推审片版本

`x-superplay-future-intelligence-fifo-v4.2-evidence-2026-12-30.mp4`，SHA-256 `d30ff8091c0e599d450daf5c166f01c756bbcba3f2282b403404092c429fdb67`。保留 30.400 秒、1080 × 1920、30 fps、912 帧和 13 条简中句级烧录字幕，配套同名 SRT。v4.1 改为原生 1080 × 1920 绘制；将等待段的两行时间轴、1 秒共线和结果高亮绑定实际字幕时码。v4.2 仅对同一源 PCM 加 6 dB 并限峰，AAC 48 kHz（SAPI 声源仍是 22.05 kHz）。与 v4.1 的解码画面 SHA-256 均为 `1e13672693693dee39d2e5efe35d08061ac9ec5591844f6811873cbe1b62f4be`。最终测得 -19.4 LUFS、LRA 1.6 LU、真峰值 -1.5 dBTP；内段最长静音 0.472 秒，片尾 0.830 秒。

| ID | 类型 | 证据 | 落点 | 改动 | 验证 | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| V42-01 | MECHANISM / DOC | v4 在 12.30 秒出现槽位叠块；v4.2 12.15–12.68 秒让二号先归位，再画一号。 | 现有未来智能提示与架构 Q04/Q08；#556 | 复位是动作时序，按交接帧检查一个独占槽只容一件。 | 抽帧 12.15、12.30、12.62、12.68 秒 | ABSORBED |
| V42-02 | PROMPT_CONSTRAINT / DOC | v4 17.18–18.50 秒证据面板滞后并空白；新版 17.18 秒即出现来源和表头，18.12、19.20 秒逐行，20.72 秒对齐到达线，22.20 秒强调接手差。 | 现有未来智能提示与架构 Q08；#556 | 证据视图和数据行按当前语音切分复核，单测画面可比较。 | 360px 抽帧与 SRT 起点对读 | ABSORBED |
| V42-03 | SCRIPT / TEST | 独立代码评审发现采集计划项目绑定与素材漏拍问题，另发现普通分镜入口丢文档 ID。 | `capture_terminal_evidence.py`、`recording_plan.py`、`visual_route.py` 及既有测试 | 复核账号/项目 ID；正常分镜带出文档 ID；按已写脚本比对素材需求覆盖。 | 录屏接收 12/12，素材阶段 38/38，S4 12/12 | ABSORBED |
| V42-04 | MECHANISM | 保持最终画面不变，v4.1 的 -25.3 LUFS 调至 v4.2 的 -19.4 LUFS；复算例无真人授权声源。 | #291/#320 | 下一条用实录或授权声轨重做词级对齐。 | 真耳听审及 ASR | OWNER_DECISION |

新版仍请先检查 12.15 秒的复位是否清楚，17.18–24.20 秒能否凭图表复述 1→4→3 与 1→6→5。再核手机端最密帧、片尾可读性和自然口吻。v4.2 把运行输出定位为队列模型，实际推理工程证据仍待 Founder 提供。T4 具名盲审及 ADR-023、生产字幕高亮、平台真实交付和 T6 同龄数据仍待完成。

### v4.2 仍需改进

| 现象 | 实测证据 | 原因与落点 |
| --- | --- | --- |
| 开头主体推进依然稀疏，后段更连贯。 | 主体 5fps 活跃率由 v4 的 7.95% 提升至 17.22%，最长停留仍约 7.6 秒。整画布最长 1.6 秒。 | 换标题和字幕不会推动队列。#556 D01 在真实题上安排请求入队、服务反馈或日志状态变化，再对同一主体区域复验。 |
| 源码和真实部署的观测仍缺。 | 17.18–24.20 秒能核对真实队列模型的输出；画面只给出文件名和逻辑时间。 | 提升到真实推理实验需要经审输入、版本、命令和输出。#554 与 #295。 |
| 音量齐了，语音仍偏平。 | 实测 LRA 1.6 LU，片尾约 0.83 秒留白。声源是 SAPI。 | #291、#320 待作者原声或获准声轨，把关键机制当口语重说，并对实际音轨重新对齐。 |
| 正式交付无法通过。 | v4.2 诊断 QC 确认媒体覆盖、时长、BT.709，仍因缺正式脚本和分镜返回 FAIL。CI 的三个任务均未启动，GitHub 报账户付款或支出限制。 | #464 配齐冻结运行时，#550 提交已签预研、Grill 与证据，再走实际分镜、合成和人审。 |
