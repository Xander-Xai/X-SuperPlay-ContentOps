---
status: experiment
canonical: false
issue: "#251"
date: 2026-12-31
---

# R2 · 社交平台视频线路最佳实践调研（中英文社区 + 平台官方规则一手核验）

> 角色：ContentOps 视频线重做调研子代理 R2。范围：英文社区（Reddit / YouTube / X / HN）、中文社区（知乎/公众号/B站/掘金/少数派/小红书）与平台官方规则。
> research（非 canonical），不是平台规则本身，也不是本账号实测。

## 0. 证据等级与工具限制
标签：`[VERIFIED_OFFICIAL]` fetch 到官方原文 / `[COMMUNITY_CONSENSUS]` ≥2 独立来源 / `[SINGLE_SOURCE]` 单一经验观点 / `[UNVERIFIED]` 仅转述 / `NOT_RUN`。
抓取状态：`FETCHED` / `SEARCH_SNIPPET_ONLY` / `BLOCKED`。
工具限制：本会话 PowerShell 被本机 `filesystem_guard.py` PreToolUse hook 阻断（无法 curl）；Reddit 的 www/old 与 zhuanlan.zhihu.com 被 WebFetch 拒绝（BLOCKED）；Write 也被同一 hook 阻断（本文件因此只能由会话回复转存）。未登录任何账号、未调用付费 API。

## 1. 英文社区

### 1.1 Reddit —— BLOCKED，只有二手转述
- `https://www.reddit.com/r/VideoEditing/search.json?...` → BLOCKED；`https://old.reddit.com/r/NewTubers/search/?q=AI%20b-roll%20retention...` → BLOCKED。
- WebSearch `site:reddit.com ...` 只返回 SEO/厂商博客，无 reddit 原帖 URL → 所有"Reddit 说法"均 SEARCH_SNIPPET_ONLY，不算一手。

唯一可核对的社区研究（FETCHED）：YouMind 博客 Jerry《YouTube 自動化與 AI 內容還能過審嗎：90 位創作者的駁回、申訴與等待資料》(2026-12-18)
`https://preview.youmind.com/zh-TW/blog/youtube-automation-ai-reused-content-monetization-study`
- 自建样本（作者声明是自选样本，有偏差）：抓取 r/PartneredYoutube、r/NewTubers 368 则帖子/留言、268 账号，筛出 N=90 第一人称记录。
- 58 例被驳/取消营利：reused content 39（67.2%）、inauthentic content 13（22.4%）；纯人工原创被挡 15 例。
- 31 例已决申诉：11 例恢复（35.5%）；样本中"纯 AI 配音或画面"3 例申诉全败（作者自己说样本太小）。
- 作者建议的人工介入：把原创视角写进脚本；不露脸频道用原声解说并加个人判断/现场细节/反例；保存工程时间轴、脚本、原始素材、多轨截图供申诉。→ `[SINGLE_SOURCE]`

### 1.2 Hacker News（Algolia API，FETCHED）
| Story | 分/评 | 状态 |
|---|---|---|
| YouTube to automatically label AI-generated videos (2026-05-27, id 48299753) | 1322 / 826 | FETCHED（前 100k 字符） |
| Launch HN: Golpo (YC S25) – AI-generated explainer videos (2025-08-13, id 44891090) | 116 / 93 | FETCHED |
| YouTube Cracks Down on AI Slop (2026-06-16, id 48550921) | 4 / 1 | FETCHED（仅评论 "Finally!"） |
| Show HN: Experimental HN Discussion to Animated Video Pipeline (id 44751311) | 1 / 0 | FETCHED |
| Show HN: Revideo – Create Videos with Code (id 40646741) | 298 / 76 | SEARCH_SNIPPET_ONLY |
| Programmatic Video Editing with Python (moviepy, id 27902717) | 257 / 42 | SEARCH_SNIPPET_ONLY |
| Why Remotion is a native macOS app (id 30956846) | 157 / 246 | SEARCH_SNIPPET_ONLY（与 AI 视频线路无关） |

HN 评论摘录（`[COMMUNITY_CONSENSUS]`）：
- 标注帖：whalesalad "There is SO much garbage on YT lately which amounts to a powerpoint deck with ai audio overlaid."；tencentshill "The idea that you can automatically detect AI generated content seems misguided. It will make mistakes."；GodelNumbering "False negatives are bad, false positives are worse as some creators could lose their source of income."；andrewstuart "The assumption that users will always hide this results in flaky auto detection."（希望自愿声明）
- Golpo 帖：ks2048（8 秒弃看）"It went too fast to read the code examples and diagrams... this looks like slop."；metalliqaz "The technical diagrams don't stay on the screen long enough for new learners to process the information."；torlok "It fills the slides in erratically, even text. No human does that... Your videos resemble printing more than drawing."；dfee "very distracting... the text generates randomly across the line."；drawnwren 发现术语 GRPO→GPRO；albumen "the service invented its own idea of what the artefact looked like."；futhey 要 "pause and see the transcript, and make edits before the video is generated"；ceroxylon 要直接修图；创始人答 "There will ultimately be a storyboard feature where you can edit frame by frame!" → 共识：生成前可编辑 storyboard/transcript 是必需人机接口；事实与视觉一致性会被自动生成破坏。
- 44751311（ozten 自述，`[SINGLE_SOURCE]`）：原想 no manual curation，实际 "a mixture of automation and manual steps"；Imagen 4 每镜头 2–4 张手工选、Veo 3 2–8 个手工选；"Voice continuity was the biggest challange."；超过 8 秒对白要手工 ffmpeg 抽尾帧续接；Imagen/Veo 当时不能 API 自动化，只能手工用 Whisk/Flow；最后退回 iMovie 手工拼。

### 1.3 英文编辑/留存实践（多为厂商/SEO 博客，SEARCH_SNIPPET_ONLY，需打折）
- L-cut（画面切 B-roll 人声不断）/ J-cut（下一句声先入）：creatorssuite.ai、pacinghouse.com、solprompter.com 多篇重复 → 方法层面 `[COMMUNITY_CONSENSUS]`（无一手日志）。
- 节奏经验值互相矛盾：每镜 3–5s / 3–7s / 5–8s；B-roll 可 3 个 1.5–2s 一组 → 说明"每 3–8 秒变一次"无官方来源，也非统一共识。
- 反对过度切：多篇引用剪辑师 Hayden Hillier-Smith 批评高速切镜"不自信"，建议剪辑点留 100–150ms 呼吸（二手引用）。
- YouTube Studio "Intro" 第一 30 秒掉人最多；"hook 最后写"（剪完再写）。音频约 -14 LUFS、峰值 < -1 dBTP、音乐比人声低 18–24 dB；粗剪用 1.5× 速度看（solprompter，`[SINGLE_SOURCE]`）。

### 1.4 YouTube / X 拆解
- YouTube 视频转录与 X 原帖本次 `NOT_RUN`（PowerShell 被 hook 阻断无法跑本地转录工具；WebFetch 读不了 YouTube/X）。
- 英文 2026 年大批厂商博客称 faceless AI 频道风险上升，引用 YouTube 2025-07-15 改名，有产品动机，不采信其数字。

## 2. 中文社区

### 2.1 可抓取的一手/准一手
| 来源 | 抓取 | 要点 |
|---|---|---|
| 什么值得买转载《38分钟口播剪到18分钟，却跨了19小时才导出：AI省下的是找剪点，不是审片》（参考知乎 QoPad、少峰说）https://post.smzdm.com/p/agg59pl7/ | FETCHED | AI 省下找剪点/删废话，没省下看片与判断；AI 把"失业保险要足额"的"额"当口头禅误删；字幕 Claude→Cloud、TokenHubHK 全程错、2026→2016；"AI会犯错不可怕，可怕的是它动了刀还不告诉你"（要求列出每处删改）；流程顺序：粗剪→B-roll→MG→字幕→导出；返工指令格式"时间点+问题+正确结果+联动范围"；验收 5 处：句首被剪、切点跳音、专名断句、字幕挡画面、B-roll/MG 遮脸；ChatCut 适合已拍好的口播，HyperFrames 适合文章改文字动效，生成式工具只补没拍到的镜头。 |
| 知乎原文 https://zhuanlan.zhihu.com/p/2065531190669481468 ；/p/2097603569184674437 | BLOCKED（403） | 通过上面转载间接获知 |
| Mooko《别再堆提示词了：AI 视频像 PPT 的真正原因，是你没排镜头顺序》2026-04-21 https://www.mooko.cn/article/206 | FETCHED | "你把'图片播放'当成了'镜头叙事'"；15 秒 4 镜：远景定调→中景动作→近景情绪→背影/留白；远景→中景 2%–6% 缓推，中景→近景动作瞬间切，近景→留白 0.2–0.5s；避坑：开头即近景、全片同景别、每镜想讲完一切、转场过多。SINGLE_SOURCE |
| 好文集转载 叫叫我阿杭（X @Astronaut_1216）2026-12-17 https://haowenji.com/articles/x-2133505451354714112 | FETCHED | A 镜（真人负责观点/情绪/信任）与 B 镜（证据/录屏/数据/空镜）；"声先画后"J-cut、"画换声留"L-cut；字幕三层（顶部段落小标/中间大字只放结论·数字且"绝不复读原话"/底部原话）；砍吸气卡壳但留"呼吸留白"；金句前 0.25s 留白；"每隔两三秒一个新落点"；章节转场 0.4–0.6s 推拉缩放不用淡入淡出；人像出现时长建议 ≤30%；拆解柱子哥（真人全屏 21%、B 镜 76%、圆窗 1.4%）。含 Renoise 推广，数字为作者自述。SINGLE_SOURCE |
| 腾讯新闻 饼干哥哥《怎么去掉 AI 视频「AI 味」的 10 个技巧》2026-11-16 https://news.qq.com/rain/a/20261117A0000K00 | FETCHED | 写具体瑕疵不写"电影感"；运镜写速度与秒数；一镜一事；按模型控制提示词长度；英文补丁句单点修；参考视频只管运镜；锚点视频锁色板；真实音频卡点；"15 秒生成片段平均只截最稳的 5 秒进时间线"，动作顺接（Match on Action）剪首尾静止帧；后期轻颗粒、手机满亮度审片。SINGLE_SOURCE |
| 大量 SEO 站（jinengtisheng、flowpixai、cutfa.st、autoshort.io、zellahq 等） | SEARCH_SNIPPET_ONLY | 重复参数：每 2–3s 变化、字幕每行 1–3 高亮词≤40%、AI 配音语速 0.85–1.15 倍起伏、每句 1–2 重音、8–12 字换气、停顿 200–400ms。疑 AI 生成，不采信为共识。 |

### 2.2 中文社区可归纳（≥2 独立来源才升共识）
- B-roll 是人像让位给证据（好文集 + smzdm 案例）→ `[COMMUNITY_CONSENSUS]`（均非官方、其一含推广）。
- 口播验收 5 处、AI 改动清单 → 仅 smzdm → `[SINGLE_SOURCE]`。
- 字幕分层/关键词高亮 → 一手仅好文集，SEO 站重复可能互抄 → `[SINGLE_SOURCE]`。
- "每 3 秒/2–3 秒必须变"：Mooko≈4s/镜、好文集 2–3s、英文 3–5/5–8s、smzdm 无 → 无统一数字；共同点只是"不能长时间同一画面"。

### 2.3 多平台原生适配（全部 SEARCH_SNIPPET_ONLY / UNVERIFIED）
- 画幅：抖音 9:16、小红书 3:4 或 9:16、B站 16:9（竖屏是另一流量池）、视频号 9:16；16:9→9:16 裁切丢约 56–70% 宽度，需重新构图。
- 开头：抖音前 3 秒；小红书封面+标题（搜索曝光占大头）；B站前 30 秒给目录；视频号靠熟人转发，"可转发性"优先。
- "一稿多铸"而非"一稿多发"；封面/标题分平台做、不用随机截帧；拍摄时多录 2–3 种开头结尾；去他平台水印。
- 来源为自媒体 SEO（yougaoku、grazy、tomarking、mtbyy 等），无官方或原帖。

## 3. 官方规则一手核验

### 3.1 YouTube `[VERIFIED_OFFICIAL]`
| 规则 | 来源 FETCHED | 原文要点 |
|---|---|---|
| AI 披露 | https://support.google.com/youtube/answer/14328491 | "We require creators to disclose AI-generated or altered content that seems realistic."四种：真人说/做没做过的事；篡改真实事件/地点影像；生成没发生的逼真场景；以音乐为主体的合成音乐。Studio "Attributes → AI use"。豁免：非写实 AI、纯美学 minor edits（滤镜/调色/脚本·缩略图·字幕辅助/修复/自己声音克隆配音/游戏画面/音频增强）。披露本身 "won't limit a video's audience or impact its eligibility to earn money"；反复不披露可被自动加标或处罚（移除、暂停 YPP）。 |
| 自动标注 | https://blog.youtube/news-and-events/improving-ai-labels-viewers-creators/ | 2026-05 起：长视频标签移到播放器下方，Shorts 标签叠在视频上；未披露但检测到 "significant photorealistic AI use" 自动加标；Studio 可纠错；Veo/Dream Screen 与 C2PA 全生成内容标签永久；标签"does not change how a video is recommended or whether it's eligible to earn money"。 |
| inauthentic / reused | https://support.google.com/youtube/answer/1311392 | 2025-07-15 "repetitious content" 改名 "inauthentic content"（"content that is repetitive or mass-produced"，一直无营利资格）；示例含 "AI-generated content made with generic or unoriginal templates giving the impression of mass production"；"channels where content feels interchangeable from video to video are not allowed to monetize"；reused content 指无 "significant original commentary"；后果：营利暂停或永久关闭。 |
| Shorts 格式 | https://support.google.com/youtube/answer/12779649 | "Up to 3 minutes."；"With a square or vertical aspect ratio." 页面无分辨率/码率/画质要求、无安全区。 |

> 纠偏：YouTube 官方没有任何"每 3–8 秒换画面""真实素材≥70%"数字；Shorts 官方无"画质要求"。

### 3.2 TikTok —— 部分 `[VERIFIED_OFFICIAL]`
- https://www.tiktok.com/community-guidelines/en/integrity-authenticity （Released Aug 25, 2026 / Effective Sept 24, 2026，FETCHED）："we require creators to label AI-generated or significantly edited content that shows realistic-looking scenes or people"；"Unlabeled content may be removed, restricted, or labeled by our team, depending on the harm it could cause."；"We don't allow content that's misleading about matters of public importance or harmful to individuals"；"Content is also ineligible for the FYF if it includes unoriginal or reused material without anything new."
- "About AI-generated content" 与 Creator Rewards 规则页未找到可 fetch 的官方直链 → `UNVERIFIED`（社区转述一致：creator label 显示 "Creator labeled as AI-generated"，自动标签不可移除；Creator Rewards 要求 "designed, filmed, and produced by you"，duet/stitch/轻微改动/简单合辑/幻灯片/纯文字覆盖不算原创；门槛 10k 粉/100k 观看/≥1 分钟等本次未核 → `NOT_RUN`）。

### 3.3 中国《人工智能生成合成内容标识办法》 `[VERIFIED_OFFICIAL]`
https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm （国信办通字〔2025〕2号，2025-03-07 印发，FETCHED）
- 第十四条："本办法自2025年9月1日起施行。"
- 第三条：显式标识="在生成合成内容或者交互场景界面中添加的，以文字、声音、图形等方式呈现并可以被用户明显感知到的标识"；隐式标识="采取技术措施在生成合成内容文件数据中添加的，不易被用户明显感知到的标识"。
- 第四条（视频）："在视频起始画面和视频播放周边的适当位置添加显著的提示标识，可以在视频末尾和中间适当位置添加显著的提示标识"；下载/复制/导出"应当确保文件中含有满足要求的显式标识"。
- 第五条：隐式标识含"生成合成内容属性信息、服务提供者名称或者编码、内容编号等制作要素信息"，鼓励数字水印。
- 第六条（发布平台）：核验到隐式标识且明确标明 → 周边加显著提示；用户已声明但无元数据 → 提示"可能为生成合成内容"；均无但检测到痕迹 → "疑似生成合成内容"；平台须"提供必要的标识功能，并提醒用户主动声明发布内容中是否包含生成合成内容"。
- 第十条：用户发布"应当主动声明并使用服务提供者提供的标识功能进行标识"；不得"恶意删除、篡改、伪造、隐匿"标识。
- 第九条：经申请可提供不含显式标识内容，但需协议约定义务并留存日志≥6 个月。
- 实际约束：视频含 AI 生成画面/音频/数字人 → 发布端用平台 AI 声明；保留隐式/显式标识，不得移除；纯人工素材+剪辑不属于"生成合成内容"。

### 3.4 平台落地公告 —— `UNVERIFIED`（官方页均未 FETCHED）
| 平台 | 检索到的说法（SEARCH_SNIPPET_ONLY） | 抓取 |
|---|---|---|
| 抖音 | 2023-05《关于人工智能生成内容的平台规范暨行业倡议》；2025-09-01《关于升级AI内容标识功能的公告》：发布界面"高级设置→发文助手→内容由AI生成"主动打标；未标且被检测 → "疑似使用了AI生成技术，请谨慎甄别"；2026 年治理 AI 批量同质化、矩阵号、AI 虚假人设。 | 尝试 https://api.amemv.com/magic/eco/runtime/release/645907a43592e704dcc222be?appType=douyin （规则中心）只返回标题与图片 → BLOCKED |
| 微信（视频号/公众号） | 2025-08-31「微信珊瑚安全」《关于进一步规范人工智能生成合成内容标识的公告》：用户发布 AI 生成合成内容需主动声明（含视频号/公众号）；不得删改隐匿标识；视频号声明选项如"内容为AI技术制作，虚构内容请谨慎甄别"。 | 官方公众号无法 fetch，媒体转载 snippet → UNVERIFIED |
| 小红书 | 2025-08-29《关于AI生成合成内容标识的公告》，发布页「设置→内容类型声明→笔记含AI合成内容」；2026 年：未主动标识被检出→补标并"限制分发"；2026-04-27《AI治理主张》四条红线（违规运营/造假/侵权/低质创作）；2026-08 起 AI 虚拟人账号需主页标注，未标被限流。 | 仅媒体转述 → UNVERIFIED |
| B站 | 2025-08-29 公告：投稿侧「创作声明→该视频使用人工智能合成技术」；未声明平台主动加标识；2023-09-14《关于"主动添加内容标识"的公告》。 | https://www.bilibili.com/read/cv42005709 返回空 → BLOCKED；余 SEARCH_SNIPPET_ONLY |

## 4. 提炼

### 4.1 内容结构
- "每 3–8 秒视觉变化"：**不是官方要求**；社区数字分歧（2–3s/3–5s/5–8s；Mooko 15s 4 镜≈4s/镜；好文集 2–3s）。共识只是"不能长期同一静帧"。
- "真实素材 ≥70%"：**本次未找到任何官方或可靠社区来源支持**；YouTube 官方用"original commentary / 原创加工 / 非模板批量"而非比例；柱子哥 21% 真人全屏只是单账号风格。→ 属教条，应改为可解释检查。
- 0–3s hook / 结果前置：抖音前 3s、YouTube 前 30s、小红书封面+标题、B站前 30s 目录、视频号可转发句——`[UNVERIFIED]` 弱共识；hook 载体**按平台不同**。
- 账号定位差异：柱子哥（人像 21%）、浙大猫学长（12 秒长试听）→ 不支持一套模板通吃。

### 4.2 去 AI 味 / 去翻页感
- 真实录屏 cursor/zoom、实操步骤用录屏或虚拟 UI：smzdm 案例 + 好文集 → `[COMMUNITY_CONSENSUS]`（弱，均个人经验）。
- L-cut/J-cut 声画错位：英文多指南 + 好文集"声先画后/画换声留" → 方法层面 `[COMMUNITY_CONSENSUS]`，是"翻页感"最直接解药。
- 静帧推拉要克制：Mooko 2%–6%、>15% 露像素；腾讯新闻"不写运镜时模型自动缓推的廉价电影感漂移正是 PPT 推拉感来源，要显式锁死"；好文集圆窗人像 + 底层缓慢漂移字墙 → "静帧+机械推拉硬凑 = 翻页感"，真实动态 clip（动作顺接、剪首尾静止帧）更"真"。
- 音效与留白：好文集金句前 0.25s 留白+低频、人声闪避、音效卡帧；smzdm 音乐自动闪避"AI 做得比人稳"；英文 -14 LUFS、音乐低 18–24 dB。
- 字幕关键词高亮 vs 整句铺屏：好文集三层字幕、大字不复读原话；SEO 站每行 1–3 高亮词≤40% → 一手仅 1 源 `[SINGLE_SOURCE]`。
- 口语化脚本与真人感配音：smzdm 第一版 AI 粗剪仍有重复句由人判断；英文 SEO"脚本不口语换什么音色都像 AI"；中文 SEO 禁"在当今/众所周知/让我们一起"。方法层面弱共识。
- 素材颗粒度：Mooko 中景需真实动作（AI 动作不稳要用风/灯/雨替代）说明生成视频也缺真实动作；腾讯新闻 15 秒只取 5 秒 → 支持"真实动态素材为主，静帧只作补充"。

### 4.3 人工介入最佳位置
1. 脚本定稿前（AI 草稿会重复、有套话；由人决定哪句留）——`[COMMUNITY_CONSENSUS]`（弱）。
2. 分镜/storyboard/transcript 可编辑点（Golpo HN 要"生成前看 transcript 并改""逐帧可编辑 storyboard"；smzdm 建议每步先确认）——`[COMMUNITY_CONSENSUS]`。
3. 配音音色 + 专名读音 + 停顿，批量生成前先听小样、锁定读音表（smzdm；中文 SEO 多音字/数字/专名；英文 clone your own voice / one voice forever）——弱共识。
4. 粗剪之后、字幕/B-roll 之前：AI 必须输出删改清单，人只做 5 处验收（smzdm）——`[SINGLE_SOURCE]`。
5. 事实/术语终审：Golpo HN（GRPO→GPRO、捏造文物外观）+ smzdm（Claude→Cloud、2026→2016）——`[COMMUNITY_CONSENSUS]`。
6. 原创性证据留存（YouMind N=90 建议存时间轴/脚本/原始素材/多轨截图）——`[SINGLE_SOURCE]`。
- 省昂贵生成额度：生成前审 storyboard/关键帧小样再生成动态片段（Golpo + HN 44751311 每镜头 2–8 选 1）——弱共识。

### 4.4 多平台原生适配
- 官方：YouTube 按形状分池——方形或竖屏且 ≤3 分钟自动成 Shorts，16:9 为长视频 `[VERIFIED_OFFICIAL]`。
- 社区摘要（`UNVERIFIED`）：不要同一条 9:16 硬塞所有平台；B站横/竖是两个池；小红书靠封面+标题+搜索；同源内容"一源多铸"——16:9 母版（B站/YouTube）与 9:16 重构图版（抖音/Shorts/视频号/小红书）是**两次剪辑**而非转码；小红书另出 3:4 封面与埋词标题；开头素材拍摄/录音阶段多录 2–3 版；标签/标题长度分别写；不用随机截帧；去他平台水印。

## 5. 社交实战证据 → 本仓库线路纠偏对照表
| 社交实战证据（等级） | 线路哪里错/缺什么 | 应改成什么阶段或门禁 |
|---|---|---|
| "每 3–8 秒视觉变化"无官方来源，社区数字分歧 2–3s/3–5s/5–8s | 若为硬门禁会误杀慢节奏教程或逼出机械切镜 | 改为**分镜级检查**：同一镜头/景别连续不超过按平台配置的上限（如抖音 5s、B站 8s）；景别必须递进（远→中→近→留白）；不设全局秒表。放 storyboard/QC。 |
| "真实素材 ≥70%" 无来源（YouTube 看原创加工而非比例） | 既可能放过"真素材但无观点"，也可能卡死纯动画讲解 | 改为两个可解释门：①每个 B-roll 可追溯真实证据或授权素材（来源+权利）；②原创加工点清单（观点、现场细节、反例、原创图表、本人录屏/录音）。比例降级为诊断指标。 |
| YouTube 官方 repetitious→inauthentic（2025-07-15），模板化/批量/可互换频道不能营利，AI 模板批量被列 | 未体现模板化/批量矩阵风险 | QC/发布前加"**不可互换性检查**"：本条与同账号近 N 条相比开场、结构、视觉主线、原创观点是否不同；不能只换 BGM/开头句。 |
| 中国《标识办法》2025-09-01：视频起始画面+播放周边显式标识、元数据隐式标识、用户主动声明、平台对未声明者补"疑似" | AIGC 标记过渡、隐式标识字段、各平台发布侧声明未进门禁 | 在 compose/交付包加**AI 内容清单**（哪些镜头/音频为生成或 AI 修改）→ 自动判定是否需平台 AI 声明 → 交付包输出声明提示+显式标识位置建议+保留隐式元数据（别用剥离元数据的转码链）；**必须人确认**。 |
| YouTube 2026-05 自动标注逼真 AI 内容，标签不影响推荐/营利；豁免非写实与轻微修饰 | 没有"是否写实、是否 AI 修改真实事件/人物"判断表 | 脚本/分镜阶段加**披露判定表**：写实？篡改真实事件/地点？让真人说没说过的话？音乐为主体？→ 触发 YouTube AI use + 中国平台 AI 声明。 |
| TikTok unoriginal/reused 无新意不进 FYF；未标逼真 AI 可被移除/限流 | 同样的"原创加工"缺口 | 与 YouTube 共用"原创加工/不可互换"门禁。 |
| Golpo HN + smzdm：生成前需可编辑 storyboard/transcript；每镜头多抽卡再人选 | 若让 AI 直接出整片再审会烧额度且返工 | 增设 **animatic/关键帧小样门**：storyboard + 首帧 + 配音小样先审，通过后才生成/渲染正式片段（storyboard 与 compose 之间）。 |
| smzdm：AI 剪口播会误删、字幕专名错；验收 5 处 | 若线路含自动剪口播/自动字幕，缺改动清单与专名热词 | ①任何自动剪辑必须输出**删改清单**供人核对；②字幕使用**账号专名/读音表**（人名、仓库名、年份）；③QC 加 5 处验收点。 |
| 好文集/英文指南：L-cut/J-cut 是去翻页感主力；静帧推拉 >10–15% 露像素且是自动漂移 AI 味来源 | 若用"静帧+Ken Burns 推拉"填时间轴 | motion/storyboard 规则：优先真实动态 clip；静帧仅允许 2%–6% 缩放并限时长；B-roll 挂载默认音频先于画面切（J/L cut）；字幕热词用词级时间码，不造假逐字高亮。 |
| 多平台：9:16≠16:9，同一母版两次剪辑；小红书封面标题、B站目录、视频号可转发句各不同（社区摘要 + YouTube 官方按形状分池佐证） | 若"一源两剪"只在转码层 | 把"一源多剪"门禁放在**脚本+分镜**层：每平台产物有自己的 hook 台词、封面、标题、开头画面；共用母版 storyline 与证据素材；切分点=脚本定稿前生成平台变体。 |
| HN/YouMind：自动检测会误报、申诉靠留存工程证据 | receipts 只记录质量状态，无"原创性证据包" | receipts 增加**原创性证据包**：工程/时间轴导出、脚本修改稿、原始素材清单、人工判断记录（可复用 creator-grill）；用于平台申诉。 |

## 6. 局限与未核验
- Reddit 原帖、知乎原帖、B站官方公告、抖音规则中心、微信公众号原文均未 FETCHED（BLOCKED 或 SEARCH_SNIPPET_ONLY）；相关说法只作 UNVERIFIED，不作一手证据。
- YouTube 转录、X 原帖：`NOT_RUN`。
- TikTok Help Center AI 标注页与 Creator Rewards 官方页未拿到可 fetch 官方 URL → `UNVERIFIED`。
- "每 3–8 秒视觉变化""真实素材 ≥70%"两个本仓库数字：无官方或可靠社区来源支持 → 应按经验启发式对待，不写成硬门禁。
- 中文 SEO/AI 生成样式站点参数未采信。
- 本文件在会话内尝试写入被本机 PreToolUse hook（filesystem_guard.py 解析错误）阻断，未落盘。

## 7. 来源清单
**官方（FETCHED）**
- https://support.google.com/youtube/answer/14328491
- https://support.google.com/youtube/answer/1311392
- https://support.google.com/youtube/answer/12779649
- https://blog.youtube/news-and-events/improving-ai-labels-viewers-creators/
- https://www.tiktok.com/community-guidelines/en/integrity-authenticity
- https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm

**社区（FETCHED）**
- https://preview.youmind.com/zh-TW/blog/youtube-automation-ai-reused-content-monetization-study
- https://hn.algolia.com/api/v1/items/48299753
- https://hn.algolia.com/api/v1/items/44891090
- https://news.ycombinator.com/item?id=44751311
- https://hn.algolia.com/api/v1/items/48550921
- https://post.smzdm.com/p/agg59pl7/
- https://www.mooko.cn/article/206
- https://haowenji.com/articles/x-2133505451354714112
- https://news.qq.com/rain/a/20261117A0000K00
- 知乎原文（BLOCKED 403）：https://zhuanlan.zhihu.com/p/2065531190669481468 ；https://zhuanlan.zhihu.com/p/2097603569184674437

**SEARCH_SNIPPET_ONLY（未采信为事实）**：抖音/微信/小红书/B站公告的媒体转述；TikTok 第三方转述（topqlearn、justclip、inayaflow 等）；中文 SEO 站与英文厂商博客；Reddit 二手汇总（reelmind、viralfaceless、getsisyphos、creatorssuite 等）。

**BLOCKED / NOT_RUN**：reddit.com、old.reddit.com；zhuanlan.zhihu.com；bilibili.com/read/cv42005709；api.amemv.com 抖音规则中心；PowerShell curl、YouTube 转录、X 帖子；Write/Edit/PowerShell（本机 hook 故障）。
