# 视频创作质量专项：为什么现有能力做不出头部作品，及 Matt 验收（2026-12-27）

审查基线：ContentOps `1c6f65396de9ddd1e5701add5a1d8b3e9e5d2953`；Easel 固定 `bb3c8ff0463f36c202454d74171682ba6e470cb1`。上一轮能力接入 [#481](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/481) 仍是 Draft，本次独立基于 main；不能把它的功能当作 main 现状。此轮不新增生产线、换 Easel pin、安装第二运营系统或开自动账号操作。

## 1. 实际样本和观察层级

以下不是头部排行榜。选择同题材、同账号任务的代表性来源；点击量不能证明画面、理解效果或商业收益。记录“直接视觉观察”“原作者公开章节/自述”“媒体截图/描述”和“未播放”各自含义。不下载原片或音轨、不截取第三方素材用于新作品，不复制特殊表达、代码场景、音轨、独特画面或风格。

| 平台、作品或公开材料 | 本轮证据 | 对 ContentOps 的可迁移做法（不是因果结论） |
|---|---|---|
| B站 [3Blue1Brown 双语《Attention》](https://www.bilibili.com/video/BV1TZ421j7Ke) / [作者原始图解](https://www.3blue1brown.com/lessons/attention/#keys) | 云端实际查看 Keys 原始图解：同组词的相关查询/键显亮、其它暗退；矩阵中点面积表达数值；局部列归一化后回填。B站官方章节 4:29 Q/K 示例、11:08 mask、13:10 V、19:19 多头。**未连续播放视频**。 | 先定义读者要解决的问题，再安排关系可见；对象身份、位置/颜色语义连续；读懂变量后再算值；不让箭头、爆框、全页大字成为内容。 |
| B站 [做视频的洛唐《5年153期视频》](https://www.bilibili.com/zh-Hans/video/BV1NprhBPEtR/) / [带时码公开观片笔记（灼落f）](https://www.bilibili.com/opus/1159151449166315544) | 云端目视 00:40 的两幅原帧：[前](https://i0.hdslb.com/bfs/note/b88f76ba489b3cd60a20929f0f926909eebee728.jpg) / [后](https://i0.hdslb.com/bfs/note/53942c076d7003f2c4a27554308365de66b0d587.jpg)，第二幅在保留节点位置的同时添加分组色带。笔记 02:08–02:54 口语稿/镜头草图，03:35–04:31 逐镜制作/配音对齐；非本轮逐秒实播。 | 从书面事实转口语，先分镜；只有空间确实有信息价值才用3D。镜头的改变必须让关系变清楚，不考核变化数量。 |
| B站 [李沐 Transformer 精读](https://www.bilibili.com/video/BV1pu411o7BE/) 与 [作者索引](https://github.com/mli/paper-reading) | 作者列全片 1:27:05、配论文；ResNet有概览与精读版本。未验证每帧。 | 未来智能允许慢讲一个机制或错误，不以一律短视频、统一切镜速度牺牲技术正确性。依据该账号禁止手动桌面录制的现有 DNA，选静态真实证据/重绘架构；不是擅自开放录屏。 |
| 抖音 [何同学快充伤电池吗](https://www.douyin.com/video/7159140560928836900)、[另一问题](https://www.douyin.com/video/7159135479307291911)、[新榜同期观察](https://newrank.cn/article/detail/21584) | 云端目视媒体原生采样：[横竖对照](https://pic.newrank.cn/mmbiz_jpg/dWDqLbRCSMMX5hwicPiaHnFJ5QctBJpcYSbujX8qxyQ5XibUkblTe05edkLp3Xkiae1n50q8r8lI1bSR03riawbIcicQ/640?wx_fmt=jpeg)；[实验双列画面](https://pic.newrank.cn/mmbiz_jpg/dWDqLbRCSMMX5hwicPiaHnFJ5QctBJpcYSLQeyq5jDjnVP3qnvQDViceudPMjTVsZ1IXWDv8nj3g7Xwo7FibxAmhUg/640?wx_fmt=jpeg)。竖版近景、比较值分置人物两侧、实物对照位置持续；横版黑边清楚可见，原问题来自同一实验。非本轮原片连续实播。 | 1024一条竖视频回答一个真实问题；真人或合法录屏为 A-roll，B-roll 只补充能看见证据的动作。同一横版素材做竖版时重排角色、标签及安全区；不机械裁剪。 |
| 小红书 [同期创作者账号页截图](https://pic.newrank.cn/mmbiz_jpg/dWDqLbRCSMMX5hwicPiaHnFJ5QctBJpcYSagiajkOnThbkbQ9iaJJZp2aHUHqokHdRkH81MibdeZPlbiaf2qOJ52rfibQ/640?wx_fmt=jpeg) | 云端目视该媒体采样，人脸+可单独读懂的题目构成封面；未取得原生播放、实机或代表性数据。 | 保持视频线，封面先回答“解决哪一个问题”；底部与右侧控件在实机校验，不强套其它平台样式。 |
| 微信视频号 | 同期媒体观察确认存在重新剪竖版；[AI调研员原创站点](https://aitanyan.com/videos/)声明可溯源、静音理解；未证明账号头部，未取得原生逐镜证据。 | 口语与分享对象对应，静音也能理解。封面/字幕/平台原生排版及实际作品均待验；不声称已核平台用户偏好。 |
| 快手 [开发者课堂 Excel 罗老师案例](https://open.kuaishou.com/docs/developerSchool/outstandingCase/excelLuo) | 作者采访从实际办公求助出发；云端看[两张采样帧](https://s2-11680.kwimgs.com/kos/nlav11680/mp_cms/2_1677571638661.ed1f59bb5ba3e346.png)，对话/说明在底部拥挤。作者自述曾停止使用干扰对白的带词背景。 | 用真实任务/角色构成情境，但不要牺牲可读性；BGM 不是必需品。谨慎使用合法自有声音或无音乐方案。 |
| YouTube [Fireship Git in 100 seconds](https://www.youtube.com/watch?v=hwP7WQkmECE) | 云端原页面明确 117 秒，原作者章节 0:09 init、0:33 stage、0:39 commit、1:12 branch、1:30 merge；视频持续 buffering，未见可辨画面。自动字幕将 Git/命令误识，部分时段已实查。 | 章节按真实操作而非等长卡片；专业术语字幕与被审命令/读音词表交叉验；不声称该视频的视觉风格已实播分析。 |
| YouTube [StatQuest Attention](https://www.youtube.com/watch?v=PSs6nxngL6k)、[Karpathy Zero-to-Hero](https://karpathy.ai/zero-to-hero.html) / [作者源码](https://github.com/karpathy/ng-video-lecture) | 作者公开章节/源码：StatQuest算例从5:34、13:27预测输出；Karpathy有原理+真实实现。无逐帧播放证据。 | 技术解释按读者完成可复算过程、实际结果和边界组织。不只是快速切屏。 |
| X | 本轮未取得可核验同题材原生视频画面或章节，不引入虚构观察；X图文资产可复用于选题，X视频不自动启用。 | 待用户授权的原生编辑器与真实作品反馈。 |

## 2. 根因与优先级：不是工具数量不够

| 环节 | 当前基线审查 | 剩余整改/验收 |
|---|---|---|
| 选题与 Grill Me | 已有路由、签前研究、creator_grill。历史 video-script 的 benchmark 主要是旧逐字稿复核，并非本轮能复看的原片；账号模板须按现有 DNA 而非任意套用。 | 只问能改变成片的问题：观看对象、为何值得讲、作者的真实判断/失败、屏幕必须看见何种证据。读原文、找原始实验，不把模型故事当事实。 |
| 脚本与导演 | M5 已有单线 ID、claim、visual_shots、evidence_need、variation，且真实执行按测量旁白时钟。历史一段旁白被静态画面填满，仓内 11月审计曾记录 96.9% 冻结而当时 QC 全绿；这是历史而非本次重测。 | 不能用“有一个动画”代替“读者懂了什么”。用内容对象、可见动作与原有 evidence_ref 锚定画面；逐镜选择真实证明或解释图。已有脚本字段能承载该责任；不另建剧本引擎。 |
| A-roll/B-roll 与素材 | 1024允许依法裁剪屏录；未来智能 DNA 禁手动录屏，允许真实静态证据；有 rights ledger、真实证据门、素材选择与 M5 Stage。 | 不把通用 stock/gen 图片当运行结果。不要随意重拍脸/声音并冒充本人。每镜的语义适配与真人审核仍缺真实样本，须用实际内容完成。 |
| 动效及构图 | `RagFlow` 原先 ink 与 bg 直接组合（账号深底、深 ink），标题对比可能低；固定每0.7秒推进而片段长2–8秒，短片的后续节点可能完全未出现。多套工具的存在不代表执行。 | 本 PR 重做这个已接入的原生 Remotion 组件，不再不停移动/插入节点，而将全部步骤固定空间，按帧时钟和作者提供的 notes/weights 推进；清楚地高亮当前步骤，浅色表面上使用深 ink；超过8状态先拆分。复杂3D、矩阵、代码依然用现有各自 backend 路由。 |
| 声音与字幕 | 已有授权 voice/ASR、读音计划、混音及人工听审；字幕阶段此前只有区间覆盖；烧录虽支持两行/缩字但没有把阅读压力传给成片审核。 | 本 PR 优先在可读字号范围内放单行，过长保留两行而非偷删，保护能容下的英文术语；在已有 SRT、compose/QC 回执记录实际 cue 时间和预估阅读压力。中英双语翻译、读音、内容同步和平衡音量须真人听/看；不自动生成声音、不提供受保护音乐。 |
| 质量/恢复 | 当前 QC 横屏帧硬缩为320×569，视觉审阅被误导；镜头只抽中点、不完整的抽帧可能绿灯。Existing production maintains quality evidence and transaction gate. | 本 PR 保持画面真实比例，补逐镜早/中/晚，失败不冒充成功；报告可诊断缺帧与实物变化，审美仍人工。对当前视频指纹匹配的前置 intro 计算真实时间偏移。 |
| 原生平台及学习 | 主线保留合法本地交付与人工发布；实际平台 draft、观众留存、单位运营成本未因新功能成立。 | 对同主题一短一长选择最适合平台的表达；人审之后才能发布。用已授权的24/72h/7d观察回看前段跳出、重播及实质性提问；不把流量做质量因果，不把高观测等同成交。 |

## 3. 工具选择，以业务贡献为准

- Easel：保留固定总合成和权限边界；[#481](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/481) 已候选接上活动 Skill、合法论文页码及原生结构预检，但不是本 PR 已合入能力；其中卡片正式 render 尚欠受控环境，不能使用 `--no-sandbox` 替代。独立论文源内容仍须人工核对。
- [Manim Community](https://github.com/ManimCommunity/manim) 是已有数学向量工具（MIT）。 [3B1B scenes](https://github.com/3b1b/videos/blob/master/LICENSE.txt) 是独立版权（CC BY-NC-SA），不复制或运行其商业素材来仿成片。[manim-voiceover](https://github.com/ManimCommunity/manim-voiceover/blob/main/examples/bookmark-example.py) 借“词语→时间锚点→动作”，不采用新在线语音服务。
- [Transformer Explainer](https://github.com/poloclub/transformer-explainer) MIT，真实浏览器需约600MB模型，不为了接入本仓而加载；借鉴输入/中间状态/输出关联，不把 GPT-2 解说为原论文编码器-解码器。
- [Remotion interpolate](https://www.remotion.dev/docs/interpolate) 与 [HyperFrames](https://github.com/heygen-com/hyperframes) 的固定帧、分层带时钟模型是现有能力。复用固定锁和子片端口，不再建立另一套剪辑时间轴。新任务借用作者的状态序列，不搬第三方视频。
- [Netflix 简中字幕专业规范](https://partnerhelp.netflixstudios.com/hc/en-us/articles/215986007-Chinese-Simplified-Timed-Text-Style-Guide) 可作审稿参考。片源类别、字宽、语种、实际屏幕不同；本仓估算16全角视觉单位、9单位/秒只是提醒，**不是国内平台硬性指标**。调整词组/句法分段和实际配音，不把字幕压小或静默改时间。
- [YouTube 官方留存解释](https://support.google.com/youtube/answer/9314415)：曲线峰值也可能因困惑重看。仅用于已授权真实复盘，不声称能预测收入。

## 4. Matt 规格、实施切片、验收停止线

使用 [Dev-Workbench AI Hero链](https://github.com/Xander-Xai/X-SuperPlay-Dev-Workbench/blob/main/README.md) 的实际规格驱动方法（用户已明确质量及范围，/grill-with-docs 派生已有约束，/to-spec、/to-tickets、/implement 的手工等价；不调用个人Codex或冒称平台原生Skill实跑）。本次先在隔离投影失败复现，再最小更改现有模板、回执、QA。

A. **有意义的原生动效。** 同一现有 `rag_flow` 动画 spec 增可选 `focus_notes` 与 `focus_weights`，后者为逐状态相对讲解时长。独立记录现有2–8秒帧钟、全状态有序可达、最终停留。作者使用真实已审要点，附现有 source_ref，而非动效模型代说。用于任意有序流程，不将任意图谱强当线性序列。不将字幕文本改写为片内大字。
B. **可信目视审查。** 真实横竖圆形诊断保持1:1；早/中/晚逐镜时间和当前文件指纹确切、抽不到不能通过。只看样点不能证明视觉审美、声画同步，也不应加同一风格硬阈值。
C. **字幕可读性。** SRT保留所有授权字句与原时间；渲染器优先可读单行，合理双行仍可用；阅读压力传现有 QC/human review。对照实际渲染字体、手机安全区、读音和真实听感，不以数值批准人审。
D. **实际题材验收（下一关）。** 在作者已审真实作品上至少对比一个工程机制短段和一个实测短段，选择一个内容场景做横/竖适配，各留成片截帧/实际音轨、现有 QC、具名人审；三件事情不能混于“能解码”：读者能复述机制、手机标签清楚、配音术语正确。真实效率与反馈改善需要连续样本；没有账号/合法音频/宿主就记 BLOCKED。禁止强行发布或采购更多工具。

## 5. 当前实测与审美冷审

同一源码的视觉QC新增回归 29/29 通过；横屏原先把圆拉成60×190驻留于320×569画面，改后保持真实横屏576×324、圆108×108；竖屏324×576、圆108×108。实际射线未改变图像比例。真实2秒H.264逐镜0.3/1.0/1.7s均抽到帧；超出片尾30s时0/3，不能报VISUAL_PASS。

原创新题材独立本地 Git 实验：共同祖先的两个文件 `timeout.txt=10, retry.txt=2`，本侧将前者改20，另一侧将后者改3；实际 `git merge --no-ff` 有两个父提交，`git show HEAD:timeout.txt`→20、`git show HEAD:retry.txt`→3。此为无冲突文本合并示例，不意味着业务正确。用相同新帧时钟的语义逻辑做独立静音矢量诊断，保持节点定位，逐项变化。第一版8秒被独立冷审拒绝作为正式作品：信息提前暴露、字小、五阶段过快、合成步骤不够明确。第二轮延长到16秒，未解释值遮住、较大数值、两个真实文件及真实命令重排；冷审发现数字动画遮挡其它数值，于是改为空白走廊运动、放大来源。最终不作为正式Remotion或真实平台结果。源代码诊断不写第二生产链，不把PDF/三方图、调试图或视频样本当真实发布。

固定 Remotion 4.0.543 依赖锁在 Dot 云临时目录实际安装（273个依赖，无用户Codex/付费），编译通过；真实 Studio 原生服务报 `uv_interface_addresses` errno 1；普通本地 Player 浏览器连接拒绝，系统 chromium 缺实际二进制（exit127），禁止无sandbox规避。原生渲染尚 BLOCKED，16秒独立 SVG 矢量诊断不是上述模板的原生渲染。字幕阶段新增用例通过，真实本地 libass 烧录与文字分段验收见 PR 记录。所有真实验收保持开放。

最终独立走廊动作诊断实际产物：1080×1920，H.264，24fps / 384帧，16.000s，仅视频轨；SHA-256 `fff3241af9f7220df40c7e39863963691af711f47fb0996541981e62b82522dc`。未写原始或第三方媒体到 Git。新增生产 `plan_clip` → `_composition_props` 绑定用例使用实际账户色板通过；本轮完整主链所需本地应用配置与生产 Remotion 宿主仍未验；验收明细见最终 PR。
