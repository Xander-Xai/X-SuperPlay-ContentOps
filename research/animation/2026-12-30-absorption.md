---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-30
---

# 未来智能 FIFO 与 1024 剪辑实测吸收回路

样片采用原创单处理位 FIFO 示例。30 秒主片版本为 `x-superplay-future-intelligence-fifo-v2-timeline-2026-12-30.mp4`，SHA-256 为 `25236ee1704b720b4af77f9be68a87f4ee4962493699686707508c0e13c0b71c`。本地交付目录保留无日期文件名的源版本与日期根目录副本，二者逐字节相同。成片为 1080 × 1920、30 fps、900 帧、30.000 秒、H.264 + AAC，使用本地 Microsoft Huihui Desktop 合成旁白、烧录简中字幕。

同引擎 18 秒 A/B 使用相同口播、字幕时钟、色板、布局元素和帧数。重新取景版在 4.200、8.333、12.600 秒发生硬重构图。三个边界的画布相邻帧亮度差均值分别为 13.2412 / 19.0860 / 15.5907，持续版分别为 5.0775 / 4.8948 / 0.0000（8-bit 灰度均值，字幕和进度条在采样区外）。三个差值来自实际解码，适合确认变化幅度，观众理解与偏好仍待人审。主片约 9–12 秒让一号离场、二号接手，约 14–22 秒以同一到达线说明二号等待从 3 秒变为 5 秒，末帧保留结论。

1024 主推 `x-superplay-1024-edit-continuity-v2-focus-2026-12-30.mp4`（SHA-256 `a4547722fc93171945c9db1450b210f84efadd423a044668c66642c8875ff91d`），25.433 秒、763 帧，相同 1080 × 1920、30 fps，Kangkang 合成旁白及句级烧录字幕，另附 SRT。v1 为 40.567 秒，最长静音 1.077 秒；v2 最长静音缩至 0.674 秒（同一 -40 dB/0.30 秒门槛），在 11.23–16.00 秒切换显示两张证据帧，数字只显示在这段。16.00–19.63 秒复看二号交接。画面全部来自原创导出及原创包装；研究中的参考帧留在本地。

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

## 做得不好 / 需要改进

| 现象 | 证据 | 根因 | 改进方向 | 建议成票或落点 |
| --- | --- | --- | --- | --- |
| 初稿密集图例和时间刻度偏小。 | 360 像素宽抽帧，约 21 秒两组时间条下方需要凝视。 | 初稿习惯按 1080 像素设计字体。 | v2 加大图例与刻度，用一条对齐线表达相同到达时间。 | 已在本地最终版修正，实际手机仍待人工复核；FI-06。 |
| 旧候选对照只改变重构图的有无，对观众理解的影响未知。 | 同一旁白、脚本和动效，4.2 / 8.333 / 12.6 秒的像素变化有差；没有真人回答理解问题。 | 工程动作可测，观众是否迷失需要真实反馈。 | 保持同一画面信息，用随机顺序先静音看，再听带旁白版。 | #550 T4，具名记时间码及答案。 |
| 合成旁白尚未做真人听感复核。 | 音轨分四个 cue 本地合成，最终 AAC 完整解码。 | 本轮没有录入作者本人声音和具名回听结论。 | 用真实声轨复跑时保留语义锚点，重新按当前声音节拍对齐。 | #291 与现有发音审阅；保留 v2 做交付对照。 |
| 自动逐词高亮的时钟不足以安全使用。 | 同文字的合成事件最后一个词超出相同摘要音频的时长；16 kHz 对照无法为当前 PCM 提供精确词对齐。 | 合成事件时基与导出 PCM 的落点存在偏差，不能直接换算为 ASS 时间。 | 现版使用句级字幕及图内焦点，可靠词级时码单独验证。 | #550 T5 与 FI-07。 |
| 样片阶段没有走现有 M5 / Easel 生产合成。 | 独立 Remotion 4.0.551 成片、FFmpeg 封装和完整解码，未取得冻结 Easel 消费回执。 | 这轮用同一引擎隔离画面因素，当前工作树无可用冻结 Easel 运行时。 | 接回主线前单独核对音画时钟、整段长度、末态和审片绑定。 | #464 / ADR-023 与 FI-08。 |
| 1024 v1 旁白有卡顿感，读数出现后停住太久。 | 15.67–21.30 秒主要展示定帧；片内若干间隔约 0.9 秒，门槛 -40 dB/0.30 秒。 | SAPI 句间和 WAV 尾静音与剪辑留白叠加。 | v2 缩减口播、修剪首末静音，将原片切点前后帧显式交替。 | #550 本地 v2；正式真人听审 #291。 |
| 1024 v1 对照小窗字偏小，数字与时钟容易看成当前统计。 | 360px 抽帧 15.73、24.63、39.97 秒，任务编号可认，右边状态字偏小，末段仍显示切点读数。 | 上下同屏分摊画幅，统计标志挂在当前回放旁。 | v2 只在读数段显示数字、单位和帧前后标签；真机盲看时复核局部小字。 | X-02、#294。 |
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
- [ ] 打开 1024 v2。先静音看两版上、下比较，口述黄色二号何时移进处理位。记下切点和回看时间。
- [ ] 在 1024 的数字读数段确认“切前/切后”与源片时码能分辨，数值能与当前回放状态分开；用手机核对行尾和右侧状态。
- [ ] 复看 1024 两版的节奏、字幕断句及合成声。把需要作者重说的句子和选择保留的比较镜头记进人审。

本地复验使用 `ffprobe -v error -count_frames -show_streams -show_format -of json <成片>` 和 `ffmpeg -v error -xerror -i <成片> -map 0:v -map 0:a -f null -`。音轨一致性使用 `ffmpeg -v error -i <成片> -map 0:a -f hash -hash sha256 -`。
