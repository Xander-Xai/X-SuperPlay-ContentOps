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
| MB-07 | MECHANISM | `<hl>` 关键词高亮仍为 `DECLARED_NOT_RENDERED`；T5 已产出 authored-ASS 与 Remotion 原生高亮隔离实渲证据（[T5 证据](2026-12-30-t5-caption-evidence.md)），采用路径待拍板。 | `#550 T5`、`#292` | 拍板采用句内 authored-ASS 着色还是主引擎原生字幕层。 | 对比 T5 两份实渲对照样本 | OWNER_DECISION |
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
