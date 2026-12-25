# 视频 A-roll / B-roll 制作专项（SPEC）

> Last verified: 2026-12-25. Draft #423, not main. 以 main `bf1a62f2` 与专项启动时的 Draft `9ffa7cf6` 为基线。此文件是可执行契约及验收计划，不是已实现/真实运营报告。AB01–06 的下述程序证据仅属 Draft #423，不是已合入主线。

关联任务：[VNext #251](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/251) · [分镜与字幕 #290](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/290) · [唯一视频候选 #423](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/423)。图文/视频仍仅两条生产主线；不再造素材库、渲染器或发布系统。

## 1. 目标与内容边界

- A-roll = 叙事主体。对技术科普，不强迫真人出镜：可为本人获权口播/实录、现场演示，或随口播推进的自制原理图/动画。后者只能解释，不证明实测性能。头像/克隆/声音/画面均分开授权，不能把人工未确认身份变成拟真头像。
- B-roll = 补充主体的话语和视觉证据、细节、上下文、转场。可截图、真实演示局部、公式/代码/结构动效、获权插画及素材；图库不得伪装成实测或技术证明。拒绝纯关键词匹配的无关素材、为动而动/模板泛滥。某集由口播或主图连续承载完全合理，不定机械 A:B 比率。
- 账号 DNA 决定内容本体：1024 真实可复现实录、裁切/脱敏、真实来源占比；未来智能专业解释型，允许自制解释动画，不偷偷搬入禁止的手动录屏。B站未来智能原生 16:9，抖音/视频号/小红书视频按该账号声明原生 9:16；同一母稿分版，不拿模糊补边冒充重排。快手已在1024 DNA，AB08 已接入同一独立原生竖版槽及本地包（规格专属、无注册账号行，真实平台未验）；YouTube 没有实际账号目标 NEEDS_OWNER_ACTION/NOT_RUN；X视频本轮不擅自启用。

## 2. 内容主链和专项合同

选题/ContentIntent → SourceArtifact/ClaimLedger/Bundle → 人工研究批准 + Grill Me → 脚本/导演方案 → 同一 `script/lines.json` 的语义 cue 与有序 `visual_shots` → 现有 asset-map / sources/assets.json 及权利 → 当前 M5 script、旁白与时间窗 → SOURCE 实材保留 / ANIMATE 如确需则显式受管 clip → storyboard → 真实合成 → 技术与人工视觉/听审 → 原生平台本地包 → 本人授权编辑器、发布、真实 URL、同龄指标/实验。无授权不外发；真实检测路径未实现仍阻断账号正式生产。

**复用已有数据**：`visual_shots` 继续用 `shot_id`、`segment_id`、`asset_id`、`visual_role`（proof/demo/explain/context/transition）、`evidence_ref`、`duration_weight`、`variation`、`visual_focus`。专项显式声明每个镜头的 `roll: A_ROLL | B_ROLL`、`motion_mode: SOURCE | ANIMATE`；`visual_focus` 简洁写出这一镜头要让观众看到什么。一个 cue 可多镜，权重依据真实时间窗、绝不重排或覆盖时钟。同一素材重复要有不同有效用途。视频源必须为已准备的本地有效画轨；首批只支持从源首帧开始的真实时间窗，不允许猜任意源内起点、片长不足时循环或冻帧冒充证据，额外裁剪应先产真实派生文件。未声明的历史项目继续历史兼容，不计专项验收。

素材以原签批的 `script/asset-map.json` placement→asset 映射及现有清单为唯一身份；作者在 bridge 的 `lines.json` `visual_shots` 中指定 shot_id/segment_id，并以 asset-map 为准，声明 asset_id 如存在必须相同。素材修改、图像/裁切/时间及实际选片改变须重新核证。SOURCE 不准被默认动效替换。当前显式 A/B-roll 视频以既有具名审过的实测旁白作唯一声轨，镜头原声默认 dub；需原生口播现场音的 A-roll 将来必须保留单独获权原声入口，先真实验证同步，不擅自混入素材音轨。ANIMATE 只生成/导入明确选择的解释镜头，不可将标为 proof 的真实素材偷换生成图；缺指定动画或可用运行时就阻断。直接 M5 入口与桥接使用同一字段容许集，拒绝未实现的 source_time_range/crop/trim/native audio 等声明不生效；仅消费经独立准备并审核的已剪素材；录屏通过下述唯一派生入口生成。显式计划的首尾必须覆盖实测时钟，只有常规时间舍入可容许，不能把未规划的静音/空镜尾巴偷塞入导出。新平台槽须先明确 A/B 规划，不将无声明旧样例判新项通过。

## 3. 实证与验收标准

| ID | 任务/现有缺口 | 完成证据 |
| --- | --- | --- |
| AB01 | bridge 丢失多镜语义；校验顺序和未知/错配资产 | 正常 reviewed bridge 实际生成多镜，改源稿签批失效；未知 cue/shot/asset/冲突映射拒绝；保留历史 |
| AB02 | A/B 与 SOURCE/ANIMATE 主体/补镜必须在同脚本明确 | 语义各自载入、独有 ID、至少一个主体；各 A/B 布局可选择不一定插 B-roll；缺须解释而非静默猜 |
| AB03 | stock/generated 冒充证明、许可仅标签 | 现有 stock_media context/transition 仅供 B-roll，生成解释非实测，错 claim/source、只供事实校验文档不得入镜，未授第三方权利拒绝 |
| AB04 | motion 旧路径强制所有镜头渲染，SOURCE 被换 | 保留实材，按同一画幅/本期证据只处理 ANIMATE；不匹配或旧 receipt、未渲的声明/覆盖实材拒绝 |
| AB05 | 1024 intake 自录进不了 M5；只声明 crop/trim 还可能露全屏 | 现有入口实际裁切/裁时、安全静音视觉派生、保留原件、帧/尺寸/源与派生哈希、具名脱敏/权利审核；当前范围不允许原片或仅声明裁切入镜。真实录屏本人提供。相同源不同窗口不串片 |
| AB06 | B-roll 素材 discover/rank/rights/实际复用未连正常项目 | 现有授权 stock 选择与当前 placement 明确关联；预览/合法本地素材、rights ledger 分开。有权真实下载与许可未获时 NOT_RUN；不复制别人的作品/音乐 |
| AB07 | 画幅、时序、镜头段落、视效与观众理解验收 | A→B→A / 实录→解释 代表片真实本地可播放；FFmpeg实际帧、时钟、原生横竖、可读性、剪切/过渡、素材真实来源可复核；silent fixture仅技术证据。不跑真实口播就不报音画同步 |
| AB08 | account_route 旧旁路、平台与账号约束漂移 | `make_content run --mode STRICT` 是唯一正式入口，内部复用 produce_video/M5；旧独立生产命令明确停用，历史证据保留；按实际账号全部已声明视频目标分槽，快手本地包不等于草稿 |
| AB09 | 五个实际已声明视频目标的分发与运营 | 已审成品/平台原生包不等于草稿；合法的原生草稿能力、账号权利与回读逐个平台真实验，无则人工编发；链接/留存/有效观看、费用和 24h/72h/7d 反馈 |
| AB10 | 回归/持续迭代 | 正反例同SHA、旧图文/视频不退、独立复验、三CI、缺运行时/本人授权标BLOCKED/NEEDS_OWNER_ACTION；首批工程就绪后实际作品而非无限架构 |

分批闭环：AB01–AB04 已有离线程序证据；AB05 已有实体派生与主链程序证据（下述），仍须本人真实录屏及审片；AB06 已有离线本地素材选择与实体程序证据（下述），真实外部来源及人工权利待验；AB08 已收口旧入口、快手本地独立槽及账号时长门；AB07 已有本地检测入口、视听硬门及程序证据（真实识别、真人听视审待验）；AB09 本人实际运营仍待验，AB10 贯穿。每批更新 #423/#251/#290 的精确 SHA/测试和未验项。没有实际授权声音、真实账户、本人审批或运行条件不伪造。

## 4. 已核验的方案选择（不是集成宣称）

- [Adobe A-roll](https://www.adobe.com/creativecloud/video/discover/a-roll.html) 与 [B-roll](https://www.adobe.com/creativecloud/video/discover/b-roll.html)：先列主体及补镜服务叙事，后剪；引入明确镜头目的而不是库存图拼贴。
- [OpenTimelineIO source/available/parent ranges](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/main/docs/tutorials/time-ranges.md)：源区间和节目时间线独立，不假定素材总长度等于有效可见时间。复用已有 M5 timeline，不再引入第二套 OTIO 调度；将其作为将来编辑交换的候选，非当前依赖。
- [FFmpeg trim/crop/setpts](https://ffmpeg.org/ffmpeg-filters.html) 和 [OBS Studio](https://github.com/obsproject/obs-studio)：保留当前手动录屏入口，优先实际处理既有获权片源，真实帧校验而非 crop 元数据；OBS 可让本人窗口采集，不能自动操作其私有屏幕。
- [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo)：素材检索与按需本地素材结合可借鉴，仓已有 stock_media 通过四种渠道、预览、权利桥接及缓存。不得照搬仅关键词自动素材/自动上传/付费TTS；先修自身既有能力，库存只作补镜。
- [B站科普创作者实作](https://www.bilibili.com/opus/1159151449166315544)：文案核实、逐句口语、分镜素材、动效曲线、封面/评论及反馈，作为专业流程参考而非抄用成片。[TikTok Creative Codes](https://ads.tiktok.com/business/en/creative-codes) 广告指南的 hook/body/close、竖屏和安全区可作视觉审查假设（不是抖音官方硬规则、不宣称其效果），B站知识内容不机械套相同节奏。


## 5. AB05 实体录屏派生与接线（Draft #423，本地工程证据）

本人的原始录屏只入场并保留（原件 SHA、独立账号、crop/最宽时间窗、来源及 claim）；原件登记的 SELF_CAPTURED 权限不是视觉使用许可。重复导入不能用新参数换掉旧权利；同原件的不同合法范围/claim 子集产生独立、内容寻址派生 ID。
原有 `scripts/ingest_recording.py` 接续三个动作：`--file` → `--derive-from <raw-id>`（可在原入场范围内缩窄 crop/trim/claim，`--redact x,y,width,height` 可重复）→ 本人完整观看成品后，以返回的未批准 rights review 模板填写真实许可及录屏确认字段 → `--register-cut <derived-id> --review-evidence <项目相对路径>`。未审派生不加入可用资产清单；原件保留、不可选择；已审派生 ID 用原 asset-map 和显式 SOURCE 镜头，同期 claim 与正式 ClaimLedger 核验。真实文件位于项目本地，不外传或自动发布。

物理 FFmpeg 裁切/时间窗重置/静态全不透明遮挡，使用无损 H.264 静音派生，剥除音频/字幕/数据流和源元数据。crop 矩形以原始显示像素为准，redact 遮挡坐标相对裁切后的画面（例如原图裁切起点 40,20，原敏区 60,30，则遮挡起点 20,10）；保守限定偶数坐标/边长、正方像素、无旋转、单可测主画轨、零起点和已实测恒定帧时钟；不接受未验证的VFR/旋转、宽范围越界或整个桌面冒充裁切。时间窗不自动补帧；比较实际PTS、帧数、时长、编码宽高、输出与同一滤镜计算的每个源帧SHA-256，实际每帧遮挡检查亮度和色度。核验原件/账号DNA/项目/claim/派生参数和输出的精确身份；使用现有 media-transform 及 rights review 记录（不是新台账）。人工审查必须绑定准确的派生/原件/变换回执/claim摘要和具名时间，确认完整观看、清除私密信息、语境保留并拥有画面使用权。仍需审查没有被定义遮挡框捕获的其他隐私和版权；技术检查不代替人审。注册或源/权利变动，主链重新核验。剪辑本身不授权发布。

**离线程序证据**：自制三色连续画面 128×96、3秒、12fps；实体裁为64×48、[1,2.5)s、18帧/1.5秒；三帧像素证明边缘裁对、遮挡黑，全18帧遮挡及源滤镜/输出帧摘要验明。另同原件不同窗独立、旧原件不变、未审核/错 claim/错账号/别名原件/不符变换均拒。现有桥接→M5 source-only→storyboard→实际素材比例(75%)→当前交付/独立审签绑定实测；既有 CLI→合成包装器以明确上游替身实测实际输入与失败保旧片（非固定 Easel 真全片、非真实工作录屏）。真实1024录屏、本人完整审片、正常口播及账号原生平台验收仍 NOT_RUN/NEEDS_OWNER_ACTION；不得以本夹具算真实运营。合法真实原声不在本静音派生阶段支持。


## 6. AB06 本地图库候选 → 本期具名选镜（Draft #423，离线程序证据）

保留现有 `stock_media`、asset-map/素材 manifest、现有 rights review 及 M5；不新建图库、引擎或授权体系。先有作者明确的 B_ROLL / context 或 transition / SOURCE 镜头，说明语境用途、cue 及最大可见秒数；必须有实质 A-roll，禁止独立素材原样分发。用 `make_content.py broll --action plan` 只读取未过期的本地候选缓存，校验来源、类型、真实目标画幅/关键词的初筛条件，返回需人确认的候选，不自动选镜。无候选则 NEEDS_LOCAL_ASSET。缓存/供应商元数据不等于真实素材或语义正确。

`--action import` 只接受已合法取得的明确本地文件：当前 provider/id/官方源页/作者/许可与实际字节；每个文件真实解码，实际单幅图或静音单主视频、方像素、原生横竖画幅（不低于项目目标）、实际帧跨度覆盖最大可见时长，无原声、附带流、拉伸、循环或冻结。公开图库免费许可绝不自动证明当前肖像/第三方权利或本期用途。保留原文件，内容寻址注册候选，不可用 pending 审核替代实际许可。重复相同来源/文件不覆盖原有权利记录，冲突拒绝。未选用候选不混入当前资产和成片指纹。

`--action review` 返回未批准模板；由真实具名审核者确认源/第三方使用许可、观看完整文件、准确归属、无误导/暗示背书、与主体合成有实质增量、符合本期语境。签审绑定精确字节、来源回执、实际帧/尺寸、账号/目标、cue/shot/视觉目的及最大窗口；`--action select` 核验现有审核、更新唯一当前作者分镜及映射，桥接、M5 素材/分镜/实际合成前、交付人审重新校验。不允许图库担当 proof/demo/主镜或生成动画输入，不允许将同图库视频反复循环/跨 cue 重用；需要另有正确的局部镜头则须重新规划及真实可审选片。实际 composer 使用的 duration 必须真实存在，若同时声明 duration_s 则须一致；实际 composer 时钟和当前有序 cue 镜头须一致；超长度/错类型/错位/别名/撤权均阻断，保留已完成旧片。

一手依据：[Pexels API](https://www.pexels.com/api/documentation/)、[Pexels License](https://www.pexels.com/license/)、[Pexels API key FAQ](https://help.pexels.com/hc/en-us/articles/900004904026-How-do-I-get-an-API-key)（2026-12-25 核验显示暂停新 key 发放，不代表旧 key 撤销）；[Pixabay API](https://pixabay.com/api/docs/)、[Pixabay License](https://pixabay.com/service/license-summary/)。Pexels 搜索视频不传 popular-only duration 参数，Pixabay 图像 orientation=vertical/horizontal、视频无此参数；所有候选版本本地筛选，广告尺寸与实际不混同。遵循真实人需检索/24h 缓存/来源展示等官方限制，不采用批量采集或无权独立分发。现行真实 API transport、ambient key、DNS 下载默认停用；只保留明确离线测试注入和已有合法本地素材，线上授权、频率/额度消耗、真实下载均 NOT_RUN/BLOCKED。不引入其他供应商绕开。

**实体证据（非真实图库授权）**：自制 1080×1920 与 1920×1080 静音 H.264 各1.5s、12fps/18帧，经本地候选→纯测试具名夹具→真实当前选镜→M5 分镜 1s 补镜、0 实测证据占比；CLI→现有合成包装器＋明确 FFmpeg 上游替身生成可解码2s静音诊断，拒换序、错时窗、撤权、超长/错误视频字段及旁路。新 pending 不改变当前交付与重渲输入指纹。真实 Pexels/Pixabay 文件/权益、本人审查、真人音轨/视效与平台运营仍未验。

## 7. AB08 唯一正式主链与平台范围（Draft #423，离线工程）

- `account_route`、平台注册路由、`brief_handoff` 和 `design_router` 对齐：经本人确认的当前账号、选题研究、Grill Me → 当前生产授权及文案审批 → `make_content.py run --mode STRICT` → 内部 `produce_video.produce` / M5 → 同一成片 QC、人审、`video_deliver` 本地交接。已获权母源用 `platform_adapt plan/prepare` 创建独立平台槽，逐槽走同一入口；不共享审批或成片。账号 DNA、YAML 账号身份、研究/brief、真实素材与目前审批有冲突先拒。1024 的 45–60 秒和未来智能的 30–300 秒按实际画轨跨度检查，不复用旧宽松 30–120 秒通过口径。
- `audio_first_plan.py`、`build_evidence_package.py`、`build_motion_film.py` 已标 `LEGACY_VIDEO_ENTRY_RETIRED`；后者旧架构引用仓内不存在的 `build_evidence_cover.py`、`build_evidence_cut.py` 和 `derive_variants.py`。历史数据和纯诊断 helper 保留，不为虚假的兼容重建旁路。直接 `m5_production.py` 仅保留只读发音检查；直接 `produce_video.py` 只允许明确本地 AUTO/REVIEW 诊断，不读取凭据、不接受在线配音/数字人/付费参数，不可覆盖有效正式成片。正式生产仍因合法本地 ASR/当前人审等阻断。
- 1024 实际声明抖音、小红书视频、快手、B站、视频号五目标（当前 DNA 的 B站为竖版）；未来智能仅 B站原生横版、抖音和视频号竖版。快手本地 1080×1920 独立槽、项目内选片、当期文案和 3:4 封面（项目约束，非官方通用硬规定）复用现持久化/审核/QC/打包/人工回填；没有独立平台注册账号，不晋升发布能力。未知或仅角色声明的平台不默默加入；YouTube 无目标账号，X 视频不在这轮扩展。
- [快手官方视频发布](https://open.kuaishou.com/platformDocs/openAbility/contentManagement/createAVideo) 区分上传、异步发布和用户授权 `user_video_publish`；[快手官方常见问题](https://open.kuaishou.com/platformDocs/other/commonProblem.html) 要求应用权限审核与用户授权；[作品查询](https://open.kuaishou.com/platformDocs/openAbility/contentManagement/searchForVideos.html) 使用独立读取权限。暂无普通用户原生草稿回读证据，不执行 uploader。官方[服务商文档](https://open.kuaishou.com/docs/develop/server/epay/open-api-new/orderQuery-new.html) 示范直达 `https://www.kuaishou.com/short-video/<encrypted id>`；仅接受该规范 URL 形状作为本地具名回填，短分享或泛域名拒绝，实际公开可访问仍须本人验证。[YouTube 插入视频](https://developers.google.com/youtube/v3/docs/videos/insert) 和 [Shorts](https://support.google.com/youtube/answer/12779649) 不等于已绑定账户或已授权草稿。
- 验收区分：L1 SPEC/架构、L2 工程、L3 静音本地技术链（不代表真实录屏/口播/视觉品质）、L4 账号原生编辑器/真人作品/发布验收 NOT_RUN、L5 24h/72h/7d 实际运营/反馈 NOT_RUN。真实账号权限、源音频和合法检测器、人听/人看/隐私确认与实际运营继续按 AB07/AB09，不能用本次夹具或登记 URL 覆盖。

## 8. AB07 口播、画面真实质量与原音边界（Draft #423）

- 保持旧 #332 禁止线上 ASR/未经授权语音传输：复用 [ASR-BACKCHECK](ASR-BACKCHECK.md) 的当前权威入口与收据，新增受审本地 whisper.cpp v1.9.6/官方固定多语 small 模型、逐版二进制/依赖和共享 FFmpeg SHA；未安装或缺本人具名同意的准确 WAV/口播文字/逐 cue 时序，正式生产在 provider 之前阻断。只接受本阶段 `existing` 的 DUB_NARRATION；不是原视频音轨、不能证明 A-roll 真人原声/口型同步。真实原声与混合访谈/实录场景留待实际许可及同步/声音专业验收，不自动拿 B-roll 原声代替口播。模型安装、听审、实际有声制作和平台验收没有进行。
- 本地检测结果有实际新 JSON/时间窗/语言/输入与运行时指纹；无有效语音、空结果或错版拒；检测整稿语序及每 cue 的文字覆盖，跨 cue 不编造精确时间。ASR 不能判断多音字音素或声音是否自然；同一当前输出的具名听审必须解释检测疑点。
- 现账号 DNA 的实际内容质量约束，不再只验画幅/成片存在。`visual_shots` 明确 `dna_role`（随实际账号配置），从已审实际选用镜头/来源与当前 picture 秒数核分类；1024 屏录证据时间达70%才满足既有账号要求，截图/库存图/动画不代替真实已安全派生并获权的录屏。未来智能可专业技术动画/代码/指标解释，不强迫录屏。复用旧构图参考 ±8pp，非证据角色偏离默认需当前具名编辑理由及同 QC 摘要确认，不强制所有主题一种构图。
- `qc_video` 使用既有帧采样分析估计最长实测静态画面（1024 10秒/未来智能14秒，考虑采样不确定度，不用通用1.5秒当账号要求）；对正式当前作品强校单一音轨实际覆盖、连续音轨和非静音信号。实际音轨可解码不证明自然、声画语义同步或真人审美。人审/平台交付必须引用当前技术 QC、来源和检测收据，未知或旧收据不等于新工作完成。
