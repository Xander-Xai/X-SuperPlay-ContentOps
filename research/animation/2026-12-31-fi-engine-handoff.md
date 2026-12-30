---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
---

# #550 未来智能连续画面与引擎交接

## 实验约定

演示目标：静音看 360px 竖屏，能沿同一排队图指出二号何时到、何时接手，以及为什么到达不变而等待多两秒。复算范围只覆盖仓库自有的单处理位 FIFO 模型。

| 假设 | 可证伪的检查 | 时点 |
| --- | --- | --- |
| H1 复算入画时保留处理位，能减少在 17 秒重新找焦点的开销 | 同一 30.4 秒旁白、13 条 SRT、数据与 9:16 画幅，在 v4.2 及作者版的 16–21 秒对照 | 扩完片之前 |
| H2 版式问题可以由一个画面引擎解决 | 同引擎同数据，一版证据接管画面，一版证据就地进场。先复核 12–24 秒，第二引擎只有可见增益才引入 | 建议切换之前 |
| H3 新工作树稳定性取决于前置锁与真实依赖发现 | 以现有入口测缺失的冻结依赖，以同一独立渲染命令复跑并核验哈希、声音和 912 帧 | 推荐链路之前 |

无人值守拷问记在本页末尾。实验接缝是同一旁白时钟上的镜头边界，以及渲染器交付的帧与音轨。复用隔离审片项目 `projects/e2e-fi-fifo-evidence` 和已有本机旁白，保持字幕释义，画面标明模型范围。测试脚本在 Git 忽略的 `.scratch/spikes/H-550-fi/`，可复跑副本随本机交付。此轮交付诊断和内部审片证据。

| #550 切片 | 可验证的交付 | 依赖 |
| --- | --- | --- |
| 参考与路由复核 | 对照入画方式与选路／缺依赖回执 | 本机只读素材、当前分支 |
| 未来智能画面对拍 | 同时钟样片，360px 检查 12–24 秒；可读再扩全片 | 上一项 |
| 第二账号与独立验收 | 真实操作录屏对拍，复跑、具名审片与选路决定 | 贡献方提供可用素材与授权 |

## 实际对照与分镜

创始人认可的准确 MP4 标识缺失。临时内部对照为 `x-superplay-future-intelligence-fifo-v4.2-evidence-2026-12-30.mp4`，SHA-256 `d30ff8091c0e599d450daf5c166f01c756bbcba3f2282b403404092c429fdb67`，从上一日交付读取。找到同名交付记录、13 条简中 SRT、原渲染目录中的 `render-v4.1.py`、`voice-v4.1.wav` 及对应的 v4.2 MP4 音轨。源脚本实际使用 **Pillow + FFmpeg**，配套 SAPI 旁白，v4.2 的声轨经过增益及限幅。18 秒 Remotion A/B 属于另一个早期对照。复算来源为 [仓库模型](../../projects/e2e-fi-fifo-evidence/sources/replay_fifo.py) 与 [输出](../../projects/e2e-fi-fifo-evidence/sources/replay.json)；本轮重跑两组值匹配。早期版本及历史八引擎结果参见 [FIFO v4 回顾](2026-12-30-fifo-v4-machine-benchmark.md) 和上一日交付的 `550-eight-engine-eval/BENCHMARK-RECEIPT.json`。历史源文读取自 `git show 78cd6a70:research/animation/2026-12-30-multi-engine-coordination-research.md`，仓库文件放置规则和账号战略也从该提交读取。

### v4.2 与未来智能候选

两条完整影片采用全程 1 fps、宽 360px 的实际解码抽帧，再关注交接时点。声音侧核对原 AAC、解码 PCM、信号与字幕时码，主观有声整片听审记为 `NOT_RUN`。时间点为片内时码。

| 时码 | v4.2 画面 | 本轮转译与复核 |
| --- | --- | --- |
| 00:00–00:03 | 问题标题和已占用处理位同时出现，约第 2 秒黄色 02 进入等待区。字幕直接问排第二要多久 | 第一个画面把问题、单处理位边界、01 同时放出，02 入场时打同尺到达刻线。参考样本先给障碍，再交给对象表演 |
| 00:05–00:11 | 进度线推进，占位者退场，原来的 02 进入同一个处理位。字幕解释顺序 | 固定轨道、同色 02 及 0–6s 比例尺。第一次接手落在约 10 秒 |
| 00:12–00:17 | 02 回到队列，01 又占位。固定到达时刻的同时延长用时，第二次交接可追踪 | 候选保持原位置、到达标记和对象。12–13 秒仍需要听见「让一号多用两秒」或知道条件切换，静音首次观看可能误认成同一次请求回退 |
| 00:17–00:21 | 原处理位替换为图表与复算输出；共用到达线清楚，但切口要重新定位 | 同引擎 v1 对拍中，replace 在 17.18 秒清掉处理位，紧接着只有来源标题。hold 降低处理位权重并让证据在下方入场，02 和原刻线一直能找到。这个局部优于临时对照的焦点连续性 |
| 00:21–00:24 | 1s 竖线连两条数据，再转向变化的用时；证据密度高但注意力明确 | v1 需要读两行表；v2 起加入按实际 3:5 画出的等待条并按原 cue 切强调列。保留原始来源名，读数明确仅覆盖模型 |
| 00:24–00:30 | 标题、刻线和片尾边界逐段变更，视觉信息推进更快 | v2 在 24.2–26.8 秒近静止 2.6 秒；v3 让处理位退居背景，标同一到达点并圈出多等的长度。代码行仍小，下一条真实工程片需直接呈现可复现命令和输入。即使轮廓更连续，声音的机械感与选题证据深度仍待人审和新题材 |

### 抖音参考

- **小白debug**，`2026-10-21_Vibe知识大赏 大模型推理引擎vLLM 是什么？ 为什么同一张 GPU 能多扛_7698986937880743211.mp4`，1920×1080 / 30fps / 787.735s，SHA-256 `b83f1c3e70d8d009a1a164daa0867afe379070958b2c22510ede04361f7afb63`。本地只读。00:00–00:06 用负载面板提出问题，00:12–00:14 让 HTTP 入口已有代码和下一步同屏，00:14–00:19 手机与右侧服务常驻，用出向虚线、回包、对勾表达一次闭环。约 00:20 切到 GPU 与请求列，随后队列变长且时钟继续跳，00:23 出现拥堵提示。约 00:46–00:50 回到命令与 API 就绪信息。大场景存在剪切，场景内部用状态接力。适用于一个因果一个画布的机制说明；横屏双列在竖屏重排为上下剧场，保留动作关系。
- **AI趋势报**，文件名以 `2026-06-05_开发没审美怎么做产品？GitHub神级项目一键复刻顶级UI！` 开头，ID `7647863360217713946`，1920×1080 / 30fps / 67.245s，SHA-256 `042440052e9b98c653a2c437db82171e526e379cdd9a736a886201ace0c6ea7e`。本地只读，00:00–00:02 用反例页面和关键词开场，约 00:04 将真实 GitHub 页面透视推进，00:06–00:10 同屏两页交代比较对象，00:12–00:22 反复切换完整视图和有价值的局部，约 00:24 转到实际页面效果。1024 适合先告诉观众失败在哪，再在固定视窗比较自录的同一界面；竖屏优先一个可读裁切窗口，有必要才并排。两条参考的画面、音轨、角色和标识只在本地查看，交付均为自制画面。

### 公开来源覆盖

官方文档、发布页和厂商展示只用于核对功能与预期负担。Easel 视频列表、Huashu 风格库、Remotion Showcase 和 HyperFrames 项目页属于项目自述或维护者策展。本轮公开页面只核验文本与可访问性，未下载或播放公开参考的音画。上述两条抖音镜头证据来自本机 MP4；抖音网页这次未核实。B 站创作者的连续批处理讲解可作机制和边界问题参考；YouTube 的 Vizuara 介绍了从 prompt 到 prefill/decode 的讲解组织，Motion Canvas 创作者示范了程序化动画的工作方式。社区个人经验只作线索。 [Easel 官方示例](https://github.com/ZJU-REAL/Easel/blob/main/README_EN.md) · [Huashu Art Motion 风格库](https://www.huasheng.ai/en/skills/huashu-art-motion/) · [Huashu Motion 展示](https://github.com/alchaincyf/huashu-motion/blob/main/README.zh-CN.md) · [Remotion Showcase](https://www.remotion.dev/showcase) · [Manim 示例库](https://docs.manim.community/en/stable/examples.html) · [HyperFrames 官方比较](https://hyperframes.heygen.com/guides/hyperframes-vs-remotion) · [B站连续批处理](https://www.bilibili.com/video/BV1gEVdzRETm/) · [YouTube Vizuara](https://www.youtube.com/watch?v=QyHHbeXqgrQ) · [Motion Canvas 创作者](https://www.youtube.com/watch?v=WTUafAwrunE)

## 链路故障与八项选择

当前生产路径由 `make_content.py` 答案／项目配置进入 `produce_video.py`，M5 前置校验调用 `motion_backend.resolve_motion_backend` 锁结论，motion stage 校验摘要并允许逐镜选择，最后 `m5_pipeline.stage_compose` 调 `assemble_easel.run`。`production_gates.MOTION_CHOICES` 在本分支远端新增了 Remotion、Manim 和 Motion Canvas，两个账号 DNA 默认仍为 Huashu Art Motion。

`probe_routes.py` 实测同项目仅给 intent 选 Remotion 仍得 `account_dna → huashu-art-motion`；显式项目后端可得 `project_config → remotion`；显式 `none` 生效；项目强换到另一个 Huashu 返回 `MOTION_DNA_CONFLICT`。因此选项已比旧报告多，意图、项目和逐镜声明仍可能给操作者不同的预期。非 Huashu 路线不在早期 preflight 逐一探测其运行时，适配器在对应阶段有明确失败，本轮未跑所有入口的完整实片。当前工作树 M5 先报 `EASEL_RUNTIME_BLOCKED`；现有验证工作树的同一解析器返回 `OK/git_head/bb3c8ff`，无需盲目扩大搜索目录。新建空工作树和已授权共享路径接入均 `NOT_RUN`。错误音轨的短片在交接验收报 `SAMPLE_AUDIO_PRESENT`。HyperFrames 导入的哈希、授权、探测、时长等合同用现有 39 个测试核查，实际这条完整候选过生产导入为 `NOT_RUN`。

| 候选与官方版本来源 | 仓库锁 / 运行观察 / 正常入口 | 决定、接替与恢复条件 |
| --- | --- | --- |
| [Easel v0.3.0](https://github.com/ZJU-REAL/Easel/releases/tag/v0.3.0) | 冻结 `bb3c8ff`；本树解析缺失，现有验证树解析 OK；`assemble_easel.py`，长处是既有整片拼接、混轨及字幕交付。历史 Test C 有 360 帧和精确拼接回执，普通 SRT 产生字体回退，显式 ASS 可绑定字体但字面与安全区仍有偏差。GitHub 固定树在浏览工具不可达，发布页可读，冻结身份取仓库 pin | **当前生产主链**。运维成本是工作树运行时、真实字体及字幕尾道。在下一阶段以同题材完整视频核对接管前后及 ADR-023，保留回滚路径 |
| [Easel v0.2.1](https://github.com/ZJU-REAL/Easel/releases/tag/v0.2.1) | 回滚 `3fe2d99`；本树 `resolve_easel.py --engine v0.2.1 --offline` 缺失，未实渲；旧回执可能仍引用它 | **建议从日常选项退役**。由冻结 v0.3.0 接替，保留旧回执引用。经明确回滚授权、核验冻结版本后恢复 |
| [Huashu Art Motion](https://github.com/alchaincyf/huashu-art-motion/releases) | 适配器要求 1.2.0，实测发现 1.2.0 与 film gate；`huashu_motion_adapter.py`。对比历史深底白板与高对比方案，旧白板的暗字、勾叉复用及独立镜头重置是模板和编排问题，当前未实渲此引擎 | **专项留用**，试撤白板自动默认。用主画布承担工程流程。指定图表或图解在 360px 实证、退出码和颜色交接均通过才单独恢复。模板、上游技能及字体需维护 |
| [Huashu Motion](https://github.com/alchaincyf/huashu-motion) | 锁 0.3.1 / `52467f9`；`huashu_motion_backend.py::resolve_runtime` 报未安装，固定提交网页未读到；适合独立 HTML 产品短片，常规入口需外部手动授权 | **暂停待补测**。先用给定主时间轴，确有独立镜头才请求锁定运行时并做静音、码率、颜色及权利交接。浏览器、素材和独立入口有维护成本 |
| [Remotion v4.0.551](https://github.com/remotion-dev/remotion/releases/tag/v4.0.551) | 本树 adapter `animation_render.py --preflight --backend remotion` 报 `RUNTIME_MISSING: missing node_modules`；另一 checkout 实测装的是 4.0.543。历史 4.0.543 夹具和专用 React 模板可播放，本轮未测试锁定版本输出 | **专项留用，保持第二主画面候选**。React 轨道适合复用成熟组件。先获准恢复 4.0.551 并对同题材复跑，检查 Chrome、模板及 [Remotion 许可](https://www.remotion.dev/docs/license) |
| [Manim 0.22.1](https://docs.manim.community/en/stable/examples.html) | 仓库锁 0.22.1；`manim_render.py --preflight` 报锁定 venv 缺失，另一虚拟环境实测 0.22.1。历史 6s 场景有实渲，公式/几何是明确专长 | **专项留用**。普通流程图留在主画布。需可发现且锁定 Cairo/Pango 与 Python 环境、短片有数学表达增益才交付 |
| [Motion Canvas 3.17.2](https://github.com/motion-canvas/motion-canvas/releases/tag/v3.17.2) | 锁 3.17.2；`motion_canvas_adapter.py --probe` 见无 node_modules、`EDITOR_EXPORT_REQUIRED`，本轮未导出。矢量信号动画和编辑器擅长，但人工导出增加复现成本。 [官方导出](https://motion-canvas.io/docs/rendering/video/) | **建议从无人值守渲染退役**，保留有现成交付的编辑器手动导入。确需某个手工镜头并有授权、同版本导出回执时恢复 |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | `media_use` / 独立片段导入基线 0.8.222、MotionClone 交接在本分支源码仍声明 0.8.33、创作指引引用 0.10.46。本机 0.8.222 与外部工作区 0.10.75 的 CLI 各自核验。本轮用后者的原生 `render` 实做 912 帧。生产侧没有 HTML 整集入口 | **本轮主链候选，限隔离试验**。维护成本集中在 CLI/Chrome/字体锁、画布源和导入契约。须拿第二账号真实素材和 ADR-023 上下游验收再定正式身份 |

退役建议按集/模板开关可逆执行。停止把 `y3_whiteboard` 深底低对比与通用勾叉当自动缺省，替代为可辨认的亮字、真实源节选与有语义的对象状态。停止独立镜头整屏硬重置和无含义的整幅淡入淡出，保留语义切章。停止无动作的长停卡与固定等长的合成音拼接，候选先试按读图需要分配停留、逐节拍引导视线，再用授权配音检查自然度。停止用 SRT 的声明字体和字号代替解析结果、移动端字面及 UI 实测。每种效果都可在具体镜头证明增益后恢复。旧 M5 片前段实际抽帧中，约 06s 亮底流程卡、约 12–18s 代码重构图、约 48–60s 暗底勾叉复用，支持模板/素材交接诊断，题材与 FIFO 不同，不能做引擎单变量排名。

建议先试 **一个主画布 + 一个时间轴 + 最终封装**。旁白时码先换成帧坐标，HyperFrames 候选负责画面和同轴句级字幕，FFmpeg 只做最终复制流封装与探测。若进入现行 Easel 主链，由 Easel 拥有最终合成及字幕烧录，画面交接只给规定长度的静音片段并预留安全区。第二个画面引擎仅在同一节拍、同一证据和画幅下能明显增加读懂率，例如真实需要 Manim 的公式推导，再测交接。运行前把实际后端、锁版本、Chrome、字体文件和本地路径解析汇总给操作者，拒绝版本不符及未结算时钟。生产切换由 [ADR-023](../../docs/adr/ADR-023-compositor-policy.md) 和现有授权决定。

## 交付与复跑回执

本机日期交付目录及原始实验目录均保留三条成片/样片。随片的 `550-fi-media-manifest.json` 有逐文件技术参数和校验值，`550-fi-repro/` 有源文件、复跑回执、预检和字体诊断、360px 联系表、两版评估及 QC 诊断。对拍对应原影片 12–24 秒。hold 取自 v1 完整片并重编码取段，replace 是同源场景的原生区间导出。两条都静音，显示同一来源字幕。变更局限在 17.18 秒起隐藏/保留处理位，并改变证据区的落位及上图区的明暗。

| 交付文件 | 秒 / 帧 | SHA-256 |
| --- | --- | --- |
| `x-superplay-future-intelligence-fifo-hyperframes-hold-v3-2026-12-31.mp4` | 30.4 / 912 | `9e4f8bedbe3f0eb5d81ba3edd9d4fa0be6c4d8ac4250f2613281e60599967abe` |
| `x-superplay-future-intelligence-fifo-hold-sample-v1-2026-12-31.mp4` | 12 / 360 | `3bb1f328946427a9fd12cdd72637539013c6ea98d52904cc61be8780fff1c67c` |
| `x-superplay-future-intelligence-fifo-replace-sample-v1-2026-12-31.mp4` | 12 / 360 | `afc4d48ee863a27ba47fb1055e79b3f7655aefc6201dbf33513981236fb07881` |

三条均为 1080×1920 / 30fps / H.264 yuv420p / BT.709 限幅，可完整解码。v3 在 HyperFrames 0.10.75、Node v26.15.0、Chrome 160.0.8195.44、FFmpeg `N-124716-g054dffd133-20260531` 下两次独立执行，耗时 54.12s 和 55.77s，MP4 哈希一致。浏览器 CDP 复核了题头、边界说明及节点的实际 Noto Sans SC 字形，输入字体、Chrome、GSAP 和 SRT 哈希在 JSON 中。全部 13 条字幕由同一份 SRT 生成并在 Chrome 画面烧录；360px 抽查没有遮住图表，逐字幕帧比对及真机 UI 测试为 `NOT_RUN`。原 v4.2 AAC 单声道 48 kHz 经复制流复用，PCM SHA-256 `3993fb219a03634a9048e76d35b2a1aa4da6436c098749cf30d9aafb45606a0f`。-19.4 LUFS、-1.5 dBTP，8 处至少 0.30s 的静音，共 3.4756s，最长 0.83s。无新增声轨。

技术出片与创作验收分开记录。相同 5fps 灰度 MAD 口径，v4.2 活跃 27.8%，最长近静止 1.6s；v2 23.8% / 2.6s；v3 25.2% / 2.4s。v3 改善了 24–27 秒，剩余近静止在 **05.0–07.4**，只有细进度线移动。约 10 秒也有「已接手」和「仍在等」短暂同屏，应让等待标签在 02 落位同一帧切换。第 12 秒再跑一组参数应有足够显眼的复验提示。静音下 17–21 秒的状态保留和同屏证据较 v4.2 顺畅，0–8 秒视觉驱动力与整体节奏仍未追平临时对照，更不能判定追平创始人基准。v3 的 `video_eval` 对账号 2.0s 阈值判 FAIL；项目 `qc_video` 的覆盖、分辨率、时长、色彩和声轨信号通过，正式脚本、分镜和实证时长未过，整体 FAIL。评估使用保留下来的本机 rubric 与模块配对，关键时间／色彩数据直接测得。判定生产验收仍需当前分支干净环境和具名人审。

在仓库根运行。下列变量分别指定已存在的 CLI、浏览器、字体和上一日对照路径；每次更换 `$scratch` 或其子目录，以便保留首跑。

```powershell
python "$delivery/550-fi-repro/render.py" --cli "$hfCli" --gsap "$gsap" --browser "$chrome" --font "$font" --baseline "$baseline" --srt "$srt" --work "$scratch/hold-v3" --output "$scratch/hold-v3.mp4"
ffprobe -v error -count_frames -show_streams -show_format -of json "$scratch/hold-v3.mp4"
ffmpeg -v error -xerror -i "$scratch/hold-v3.mp4" -map 0:v -map 0:a -f null -
python scripts/video_eval.py "$scratch/hold-v3.mp4" --account future-intelligence
python "$delivery/550-fi-repro/probe_routes.py" --other-worktree "$knownEaselWorktree"
python scripts/resolve_easel.py --offline
python scripts/animation_render.py projects/e2e-fi-fifo-evidence --backend remotion --preflight --json
python scripts/manim_render.py projects/e2e-fi-fifo-evidence --preflight --json
python scripts/motion_canvas_adapter.py projects/e2e-fi-fifo-evidence --probe --json
python -m pytest -q tests/test_hyperframes_import.py
```

启动时当前分支落后九个提交。同步后，从未跟踪的七份文件中五份与远端相同，两份差异保留在工作树且未纳入本次提交，分别为 `config/media/video-eval-rubric.json` 和 `src/contentops/media/video_eval.py`。它们涉及上一轮阈值及来源标签，继续留作待归档工作。独立复验要求用一份干净的分支配置。导入合同 39 项通过，`python scripts/dev_check.py` 12/12 通过。规范轴只提交实验 Markdown，媒体、代码、日志均在本地。规格轴交付了单账号同题材样片、可播放全段和明确失败，完整生产验收保持开放。隔离工作和交付副本保留，未安排清理。

## 第 2 条自动化与待拍板

1. 在同一 worktree 打开本页与日期交付目录的 `550-fi-media-manifest.json`。按 1024 DNA 选择有真实操作录屏权限的现成项目。借《AI趋势报》00:00–00:10 的做法，只在固定视窗上对拍「实录原样」和「有证据焦点的局部取景」。先测试一个代表段，不沿用 FIFO 当外部产品实测。
2. 第 3 条独立验收复查三个窗口。先静音在 360px 做 05–07、12–13、17–21 秒盲看，再带旁白看完整片和真机 UI。复述「二号到达相同、前项多用两秒、等待从三到五」并确认片尾代码可复现。答对前和具名收据齐备前，验收保持开放。
3. 需创始人确认认可基准片的文件或 SHA-256、允许用于正式出片的旁白与真实工程题材、以及是否授权在隔离环境验证锁定 Remotion、共用 Easel 或推进 ADR-023 的整片替代验收。这些决定不妨碍第 2 条开展已授权的 1024 对拍。
4. `NOT_RUN`：主观有声整片审片、正式题材与预研及 Creator Grill、当前成片经冻结 Easel 或 HyperFrames 生产导入的端到端复跑、缺依赖情况下完整入口矩阵、全新的工作树依赖装配、实际第二引擎混合成片、逐帧字幕可见性、1024 真实录屏实测、真机平台和具名批准。当前缺乏第二画面引擎的可见增益证据，优先用第二账号真实素材测单主画布。
