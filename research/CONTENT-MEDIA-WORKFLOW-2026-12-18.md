---
canonical: false
status: active_research
verified_on: 2026-12-18
---

# 内容形式自适应、素材与音频：实查与小步接入

> Last verified: 2026-12-18

## 1. 先分清已有、未合入和缺口

基线 [main f633d16](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/tree/f633d16bc5d03b873ec28db7f047eeffa1033ac9)。只评估制作，不改变发布、版权、付费、研究、Bundle 审批或 Easel pin。

| 位置 | 已核实 | 不算已完成 |
| --- | --- | --- |
| 独立 S4 CLI `scripts/design_router.py`；M5 `stage_motion` → `src/contentops/media/motion_planner.py` | S4 能单独规划受众、时长、策略，未证实自动喂给 M5；M5 按账户、镜头用途、内容和素材选择 Huashu 表达，可显式逐镜头选 Remotion、Manim、Motion Canvas | 不存在统筹「不加动效 / 2D / 必须 3D / 必须实录」并对每镜说明理由的通用选题卡。音频和图文也不会自动继承这些镜头决策 |
| `scripts/manim_render.py`、`scripts/manim_scenes.py` 与 `runtime/manim.lock.json` | 两个现成入口：公式揭示与注意力矩阵；模板按预先校验的输入绘制，锁定 Windows 路径 | 使用 Pango Text，不是 MathTex，不计算 Softmax，不证明公式标准排版，也不证明新机器已可运行 |
| `scripts/animation_render.py` 和 `extensions/animation-remotion` | 已有 Remotion 注释、流程、工程/3D 镜头合约、资产登记和重渲；不是整集出片入口 | 不能把合约或 npm lock 当实跑，高质量 3D 本身不等于解释增量 |
| `make_content.py` → graphic package、`render_article.py` / `render_cards.py` | 已有 Bundle 基础、图文包装、离线产物和权利审核 | 没看到同一公式、例题、代码输出同时驱动一段视频和图文的已验收证据 |
| `media_use_adapter.py` → `stage_media_use` → Easel | HyperFrames 0.8.222 只授权离线素材候选、匹配、导入；已有 Rights Gate，来源、哈希和台账；无网络、付费或跨项目许可 | 不是全片 HyperFrames 渲染；外部素材发现、逐项核权、核署名与商用/二改以人工为准 |
| `src/contentops/media/bgm_planner.py`；Easel v0.3.0 pinned `assemble.py` | 有响度、情绪和署名 Planner，但原先只有测试调用；用 Easel 时原片底轨可随旁白闪避，BGM 本身仅走固定 `bgm_volume` 混音 | 不能把原片底轨闪避当 BGM 闪避，也不能把单元测试当真实音频 |

候选：[#238](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/238) `0bd3fa6` 有真实的 HyperFrames 渲染入口、模板和 Audio-First 时间线，但没有合入，而且该候选所需 CI 曾失败；仅借鉴物料槽位校验和词级时间对齐。其 audio library 的 BGM 列表为空，不能当授权音乐库。 [#283](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/283) `722bf55` 主要有图文发布范围和 X 候选；[#287](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/287) `b46364a` 增加图文候选和跨线证据，无成熟混音或全栈替代；[#288](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/288) `e8fc5ea` 是 Easel 技术小样与决策，不提供制作质量验收。

## 2. GitHub 选型：查真实工程位置，不拿 Stars 做决策

| 外部项目 | 证据与维护 | 决定 |
| --- | --- | --- |
| **HyperFrames** | Apache-2.0，查询主线 `08a9f3f`。支持项目内 HTML 时间线、检查、渲染；官方 [媒体操作](https://github.com/heygen-com/hyperframes/blob/main/skills/media-use/references/operations.md) 已有音量自动化和离线 FFmpeg 做法。[仓库](https://github.com/heygen-com/hyperframes) | **复用已授权的离线部分；隔离试做一个镜头模板，而非替换 Easel。** 模板、字体、插件、媒体分别核权。外部静态资产无许可则不进入成品 |
| **Remotion / Manim Community** | [Remotion 许可原文](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md)，自定义许可、不是 MIT；主线 `6cbcdc1`；需按当前实际使用身份核条件，不迁移到托管或商业产品。[Manim](https://github.com/ManimCommunity/manim) MIT，主线 `637c86f`，数学场景引擎而非制片系统 | **保留现有镜头适配器。** 屏幕证据标注/代码优先现有 Remotion；矩阵位置与公式逐步变化优先 Manim；3D 只有遮挡、空间或视角本身承载概念才启用。三者不必同片齐上 |
| **Typst / Quarto** | [Typst](https://github.com/typst/typst) Apache-2.0，主线 `1af45c6`；有数学排版和 [SVG 导出](https://github.com/typst/typst/blob/main/docs/dev/architecture.md)。[Quarto](https://github.com/quarto-dev/quarto-cli) 主线 `9f63ae2`，是完整技术出版项目；[原生公式、图表、代码](https://quarto.org/docs/authoring/markdown-basics.html) 是可借鉴的文章能力 | **公式先试 Typst SVG（或审查现有本地排版能力），不为了一个公式另建图文栈。** SVG 作为渲染产物，母稿保留可读源和 ALT；平台不支持时用清晰 PNG 和文字公式，核移动端。Quarto 只借鉴技术文章组织，不替换六站适配器、不加载 Notebook 执行 |
| **Openverse** | [搜索主仓](https://github.com/WordPress/openverse) MIT，`a361cd4`；旧 `openverse-api` 仓已归档；[服务条款](https://docs.openverse.org/terms_of_service) 明说平台不核证条目的权利状态 | **资产发现备选，首轮人工。** 从原发布页确认作者、版权、商用和二改条款及有效时间，再走现有权利入口；只用明确获准资产。搜索结果和软件 MIT 不是音乐、图片的授权 |
| **MoneyPrinterTurbo / ShortGPT** | 前者 MIT，`5b2e32d`，其 [真实任务代码](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/task.py) 有素材供应商、音轨、字幕流水线；后者 [MIT、experimental](https://github.com/RayVentura/ShortGPT)，stable 的 GitHub 推送记录止于 2025-02-10 | **不整套接入。** 批量短视频自动化不是高质量技术科普的首要需求；借用「镜头列表 + 音轨 + 字幕」作法即可，继续保留出处、具名批准、真实画面和成本门 |
| **FFmpeg / Shotcut** | [FFmpeg 侧链实现](https://github.com/FFmpeg/FFmpeg/blob/master/libavfilter/af_sidechaincompress.c) 已能做降压、混合与限幅；[Shotcut](https://github.com/mltframework/shotcut) GPL-3.0 完整编辑器，近期维护 | **接入本机 FFmpeg**，不打包分发；Shotcut 是人工精修的可选工具，不再引进一个自动渲染栈 |

## 3. 优先次序：先让一个真实题目过美学与事实门，再扩能力

1. **P0 表达决策不绑定引擎。** 在现有 S4 设计与 M5 的逐镜头计划旁，把「观众要理解什么 → 最简单的画面 → 何时升级」写清。技术原理：静态图先行，随步骤变化才用 2D，3D 只用于必须看出空间关系的镜头；产品实测：真实操作录屏 + 简洁标注；观点/新闻：原证据 + 干净排版，必要时只文字、不配乐。对标时每个参考只提炼可复用的节奏、信息层级、转场逻辑；脚本、画面、素材自行制作。验收用「技术公式」「产品演示」「行业观点」三个真实选题，三者不得机械套同一个视觉模板；先做主片最难 45–60 秒，此片段只用于看清错误、可读性和审美，不替代首篇完整验收。
2. **P1 图文同源。** 第一篇目标为「Transformer Self-Attention」：经审核的计算输入和公式源 → 可复算的 Q/K/V 数据、同源 SVG/PNG → Manim/Remotion 镜头与现有图文母稿，配 PyTorch 示例及可执行测试。以文章可读、实际导出图片和手机端实际显示为证；人工逐项核数据、维度、字体、ALT、版式、动效及版权。平面已有足够解释力，不新加 3D 软件；只有最难镜头验收出现可量化缺口才试 #238 的单个模板。
3. **P0 本地素材试听，本分支已落地。** 一条命令从现有项目资产表挑选已过权利门、同哈希的本地 BGM；手选情绪优先，内容类型其次，账号只作偏好；缺可用素材显式 `NO_BGM`。依据实测响度定增益，旁白出现时压背景，不因同时混两轨而削弱旁白；输出再实测时长、响度和峰值。去掉自动增益并不等于人工听感验收。保留修改前的生产路径，本地试听不改 M5、不接供应商、不改锁，不覆盖任何文件。

```sh
python scripts/audition_bgm.py --project projects/_local/<项目> --voice audio/narration.wav --account x-superplay-future-intelligence --content-type engineering_deep_dive
```

通过后项目私有 `.verify-tmp/bgm-audition-*/` 内有 mix.wav 与凭证，保持 `production_ready=false` 和 `publish_authorized=false`。用原旁白作对照；专注解释的段落默认允许不配乐，不随机取网图或自动抓音乐。真实可交付首期还要通过手机可读、朗读准确、专业内容人工审核、实际编辑产物、素材权利与整片 QC；没有证据不得打勾。

## 4. 从公开创作实践提取可验收的做法

| 原始来源 | 学什么 | 在 ContentOps 审什么 |
| --- | --- | --- |
| [3Blue1Brown 的注意力课程](https://www.3blue1brown.com/lessons/attention/) 与 [制作代码许可](https://github.com/3b1b/videos/blob/master/README.md) | 原课用真实语言例子引出关系，再展开 Q/K、关系权重、V 和多头。学「一个例子贯穿」「相同对象持续用同一视觉标记」，不是学背景颜色或照描分镜。Manim 引擎 MIT，并不等于该视频源码、音乐或素材可用于商用；视频代码是 CC BY-NC-SA 4.0 | 技术稿先过公式/计算审校；镜头里每个变化对应一句解释；配图保有同一例题但重新排版、自绘及自编程 |
| [YouTube 创作者：封面和标题](https://support.google.com/youtube/answer/12340300) / [留存](https://support.google.com/youtube/answer/9314415) / [字幕](https://support.google.com/youtube/answer/2734796) | 标题、封面和开头承诺一致；看真实留存定位段落；字幕与语音对齐，并检查专有词 | 开头给观众一个明确问题、对照或操作，不用长频道片头；人工试播第一段；字幕叠层与音频逐段检查。只有本人发出后看对应平台实际可得数据；YouTube 的 30 秒口径不照搬 X/国内平台，不承诺推荐或流量 |
| [哔哩哔哩创作中心的封面实践](https://www.bilibili.com/opus/604733602895505877) / [投稿标注](https://www.bilibili.com/opus/1208869908996161576)；[抖音内容标识规范](https://trust.douyin.com/article/7151778480801102) | 内容所属分区和封面样式应匹配题材；AI 合成等标注意识从制片阶段保留 | 检查原始/加工/生成镜头声明是否与使用情况一致；竖屏重新构图，不盲裁横屏；在实际允许的原生预览核封面安全区及字幕遮挡 |
| [知乎科技创作者指南](https://event.zhihu.com/tech-creator-guide/)；[Julia Evans 的技术图解方法](https://jvns.ca/blog/2018/12/09/how-do-you-document-a-tech-project-with-comics/) | 知乎文章适合完整观点/方法，实证与代码能帮助读者；技术图先定它要解释什么，再定画法 | 母稿保留清楚观点、自己真实贡献与来源，图文不能照贴口播；图片、公式、代码不能只作装饰；检验一名陌生读者能否从配图或代码找到答案 |

「头部质量」是对照一个具体作品和证据逐项评审，不是声称达到某个博主的播放量，也不是所有题材同样复杂。

## 5. 系统审计分级：强项不重做，短板按证据扩建

| 分类 | 实际项目状态 | 应保留或增强的接缝 |
| --- | --- | --- |
| **强，实查代码和历史凭证** | 有预研究、事实来源、素材权利、审批、Easel 合成、逐镜头动效入口、客观 QC 和发布隔离 | 继续用 ClaimLedger、Bundle、Account DNA、已有 M5 与图文包；不新建引擎框架或账本 |
| **弱，需要增强** | 账号风格偏好存在，但「为何这一段该静态/动起来/真录屏/空间表达」无法在所有题材统一复用；有 BGM 策略但此前没试听渲染；图文与视频素材可共享而未证明共用技术内容源 | 先把一张导演卡绑定现有 S4/M5（每段目的、最简表现、如何验），用同一研究、例题和视觉资产供图文及视频；试听入口保持可选 |
| **缺，需要新补** | 没有覆盖选题→故事板→旁白→素材→混音→最终平台预览的人能执行的专业质量协议；没有渲染后人工对照、明确的素材查询与版权交接、对比参考记录、跨宿主验收矩阵 | 下阶段把验收字段写进**现有**门禁、收据和检查单；先支持人工找素材+授权导入，自动获取只在安全边界与收益证据俱全后另议。逐项补配音术语字典、音乐与音效位置、字幕碰撞、横竖版构图、封面、平台原生排版和 AIGC/引用核验 |
| **未验，不当成缺失也不宣称通过** | 三个题材各自完整成品与移动复核、实际付费成本和工时、授权账号平台原生效果、Claude Code/Codex 盲跑恢复、本人或目标观众反馈 | 先记 NOT_RUN/BLOCKED 与责任方；平台与订阅不足不代跑、真实数据不补造，不升级到可发布 |

## 6. 可重复制片验收：三种题材 × 两种宿主，而不是「做一条片就算」

| 真实输入 | 合理表达与原生成品 | 必须看到的证据 |
| --- | --- | --- |
| **技术原理：Transformer Self-Attention** | 主片 4–6 分钟完成「能讲明白、能手算」；图文/测试补全 PyTorch 代码。静态结构→2D 数据流，只有说明空间关系确有增量才 3D | 逐条核公式、维度和例题；陌生观众能复算一行；用同源数据运行代码，与视频和文章中关键数字相同；手机上看清变量 |
| **产品实测：用一个已授权自己的 Agent/RAG 项目完成同一个真实任务** | 真实录屏与局部注释为主、必要时流程简图；图文写前提、复现和局限 | 封面承诺和任务一致；输入、关键操作、可观察输出可追；没有模型表演冒充用户实际；敏感信息脱敏；短版不是任意裁切 |
| **行业观点：选一个与账号定位相关且具有一手证据的可争论议题** | 证据图+克制旁白/原素材，没必要时用静态标题/图表；图文直接亮观点并界定证据、反例与边界 | 原文可查；事实与推断分开；封面不夸张；每张图服务一个判断；静音较清楚时允许全程无 BGM |

每一组都用真实输入，不重复缩放同一种模板凑数量。审核完成顺序：
1. **选题/导演卡**：硬验用户收益、原创增量、来源、表达选择和排除理由；锁定目标平台和画幅。无证据不进入正式制作。
2. **镜头与图文预审**：先看 4–6 格关键分镜、标题封面、最难的一段解释或证据镜头；文字、声音、镜头不能互相打架。
3. **硬 QC + 人看/听**：解码、长度、时序、所需的两种画幅或平台样式、音轨、字幕安全区与断行、峰值、敏感信息和版权自动检查；真人用手机扬声器与耳机各听一遍重点段，观看无声字幕版，在目标平台原生预览核留白。画面漂亮但事实错、音乐盖住关键词、公式看不清、平台预览裁断，均退回。
4. **交付与复盘**：保留可编辑源、母稿、最终视频/图文/封面/字幕、代理审校版本、引用和权利凭证；只由本人审核/发布。对新内容保存可获得且同龄的数据和人力、机器渲染、调用成本，区分收益与相关性。
5. **跨宿主复跑**：最终同一 Git SHA 和锁、隔离工作目录、三份相同的来源包，Claude Code/Codex 各 3 次新会话，提示只说自然语言目标，不给技能名、命令、输出路径。记录宿主版本、实际加载规则、模板选择及证据、输出哈希、耗时与阻断；同一质量门审这 6 份成品，不要求创作字节一致。各宿主另做一次中断后的重进，子镜头变更只重渲受影响片段；拒绝跳过审批和未授权素材。CLI/CI 可在没有宿主时跑，但不计为宿主通过；Codex 默认 `BLOCKED_NO_QUOTA_AUTHORIZATION`，不启动、不代跑。Claude Code 或能力未授权同理。

下阶段先做导演卡、复用文档和质量闸门，再按真正的不足引入部件。工时未知先实测，不以架构完成度、示例数量或上游名字代替运营效果。
