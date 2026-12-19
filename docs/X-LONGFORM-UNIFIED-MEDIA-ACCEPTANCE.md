# X 长文、多形式运营与共用视觉：验收基线

范围：图文及视频两条生产线，X 是平台适配器。本文是本次需求的唯一**追溯索引**，不另立写作、媒体授权、发布或运营规则。遇到仓库里其他同名 R 编号，以本文标题限定命名空间。需求来自本次所有者确认的 D01–D08、原始 50 项、20 个端到端检查与 L1–L8。除明确标为探索、暂缓或有条件的外，不得将需求降级。

## 如何读取证据

- 整改起点：main `f633d16bc5d03b873ec28db7f047eeffa1033ac9`；#266 长文/选择门禁 `dee3ecb9669cf2f7049b65cd424065899e20f96b`；#274 图文 `551495cea58ad62e607f72a77648fe1f98a6a723`。三者并非集成树。下方“基线状态”仅说明这些快照，**不是**对本 PR 的预授权或通过声明。
- `INHERITED` 是复用方式，不豁免验收；`DOCUMENTED` 为规则，`IMPLEMENTED` 为可定位实现，`VERIFIED_OFFLINE` 为固定版本定向测试，`VERIFIED_LIVE` 仅限真实环境/对象；其余分别为 `PARTIAL`、`BLOCKED`、`NOT_RUN`、`DEFERRED`。外部平台事实未实机确认为 `NOT_CONFIRMED`。一个环节的状态不能传递给另一个环节。
- 表中短名对应下面的实现、规范和回归；“复核/产物”是可判定的证据要求，不是已运行声明。执行者在 PR 或已有验收回执绑定**最终 head、实际跑过的入口、断言结果、真实证据位置、尚缺项**；引用私有证据时只留不泄露内容的状态。状态升级需要对应回执。
- 起点的证据：[main CI](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50067133812)、[#266 CI](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/49032306219)、[#274 CI](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/49030609766)。起点离线复核已发现错计费单位、损坏图片、URL 被误报已核验、CLI 探测与执行不一致、可清除活跃租约和日常入口拒绝长文；其余通过项不得因这些缺陷而无理由重写。

|短名|复用的规范 / 实现|具体验证位置（基线或目标）|
|---|---|---|
|RESEARCH|docs/PRECOPY-RESEARCH.md；src/contentops/workflow/preresearch.py；src/contentops/evidence/claim_ledger.py|tests/test_precopy_research.py；LF 的 FactsVerificationTest / DeliveryLifecycleTest|
|LF|#266 src/contentops/publish/x_longform.py、x_longform_package.py、x_formats.py；scripts/x_longform.py|tests/test_x_longform.py 的 CatalogTest、NumberCounterexampleTest、MediaCounterexampleTest、PackageTest、DeliveryLifecycleTest|
|COPY|skills/x-high-engagement-copywriter/SKILL.md 及 references/long-form-writing.md（#266）|LF 的 LongformValidationTest；实际作品及本人评阅|
|OPS|skills/x-organic-growth-operator/SKILL.md、references/interaction-v1.md、references/content-forms-and-image-production.md（#266）|docs/X-LOCAL-LEARNING-LOOP.md；tests/test_x_daily.py、test_x_post.py；实际复盘|
|LEARN|scripts/x_learning_loop.py、src/contentops/x_growth_metrics.py、src/contentops/x/experience.py；#266 src/contentops/publish/x_posts_table.py|tests/test_x_learning_loop.py 的同龄、草稿、缺失、重复快照、不可归因反例|
|QC|src/contentops/publish/x_image.py；#266 LF 的媒体角色/摘要/图片文件及交付门禁；现有媒体权利审核|LF 的 MediaCounterexampleTest / PackageTest；解码、400px 预览、本人视觉意见|
|GEN|#266 scripts/image_task.py、scripts/generate_image.py；src/contentops/media/image_provider_route.py、image_execution.py；既有 MiniMax 计费、缓存和恢复|tests/test_image_provider_route.py、test_image_execution.py、test_minimax_image.py；原始 CLI 参数解析到假 Provider|
|ROUTE|AGENTS.md、配置与宿主 Skills；src/contentops/workflow/x_daily.py；#274 图文手工包、现有视频/Bundle 交付门禁|tests/test_x_daily.py、test_graphic_workflow.py、test_delivery_gate.py、#274 test_graphic_platform_scope.py；正常宿主对话回执|

## D01–D08 验收口径

|领域及扩展编号|验收范围（不另建生产或运营系统）|
|---|---|
|D01 RES01–12|真实调查、最新一手资料、价值完整性；区分事实/推断/判断/理论/实测；主动反证与计算；冻结版本并重审。私有研究与读者文章分离。对数据型题材核查模型入口/版本、订阅权益与动态额度、API 输入/缓存/输出、超额 Credits、真实与估算任务成本、基准条件、受众选择与成本优化，不把四种收费口径混写；非数据文章不硬套栏目。|
|D02 WR01–20|短帖、长单帖、Articles、Thread 按意图选，不得暗换；官方规格、仓库限制、账号权限分开。保留六种结构（新闻解读、教程、测评、商业分析、复盘、长效指南）。标题和开头说明收益、中心判断和边界清楚，案例及引用真实或标注、移动端易读、完整校对与手工交付。原创奖励须本人实质输入/改写/审核；普通写作可给经核查草稿，绝不自授平台资格。|
|D03 VIS01–18、CV01–06|按需规划角色、文件数和位置。Cover 聚焦主题；Data 确定性；Evidence 只准真实证据；Diagram 解释关系；Share Card 可独立阅读。局部改稿、系列样式、权利/ALT/指纹、完整解码和约 400px 预览、图文联合人审。1500×600 封面与正文候选尺寸不等于官方保证；实机检查前 NOT_CONFIRMED。|
|D04 IG01–18|同一视觉任务、选择、成本口径、资产与 QC，用于图文和视频；不强求 Provider 共用 API。每新任务先选，批内不逐张重复问；变更 Provider、内容、数量、轮次或费用须重授。宿主无工具、无人选择、未知结果一律不擅自代选/重试。真实截图、已有授权素材、确定性图独立可用。|
|D05 OP01–10|区分形式、媒体、互动及栏目。P0 短帖、单图、长帖、Articles、Reply、Quote；P1 Thread、多图卡、Poll、GIF、短视频、系列；P2 长视频、Spaces、Community；P3 直播、订阅。外部规则与创作者个案分级，相关≠因果。可选试验 14 天、长内容两篇/知识卡一组/Thread 一次、有问题才投票/有素材才录制；不是配额。每日原创≤3，优先账号安全；单变量与成本上限，数据不足、警告或超时即停。|
|D06 LE01–10|重用来源及素材、记录本人实际修改、认可和拒绝，区分建议与批准；不抄同行；不为一次结果改账号策略。复用私有台账。按形式提取可得指标、T+24h/T+72h/T+7d，同龄比较，记录工时/重做/现金/额度；不可得留缺、账号增长或收入不归因于一篇稿。|
|D07 UX01–12|正常宿主用一句自然语言识别目标/Skill/格式，继承已知上下文；仅在原创、具名研究签署、生成/预算、视觉/发布等关键节点等人，不浪费加载、读取和规划。能回到同任务、给状态和下一步、交付可打开的文件；CLI/函数回归不能替代宿主实跑。|
|D08 GOV01–20|两产线＋X 适配与共享媒体、单一规则来源、向后兼容、最小变更、保护私有资料，维持 Bundle/授权/人工发布边界。50 项完整、逐项追溯、防漂移、独立审查、反例、真实状态、隔离 worktree、可审查 PR 与精确 CI；只改可复现缺陷，必需证据齐备即停。|

## 原始 50 项及其验收证据

|原始编号|不应丢失的能力 / 验收边界|扩展范围|规则/实现/测试 → 复核或交付证据|基线状态|
|---|---|---|---|---|
|R01|保留完整内部研究，另交付以读者决策为主线的文章|D01 RES11；D02 WR11–18|RESEARCH＋COPY §2：研究包与发布正文分别可读；公共稿不含私有材料|DOCUMENTED|
|R02|交稿前主动核查事实、反证、数据及推导|D01 RES06–09；D02 WR19|RESEARCH＋LF NumberCounterexampleTest：人工可追溯最新来源及重算记录|PARTIAL|
|R03|换版后的正文和图不能沿用旧模型/旧数据|D01 RES12；D03 VIS04–06、17|LF facts lock、render input digest、DeliveryLifecycleTest；改事实须重审文章和相关图|PARTIAL|
|R04|承诺四张图就有四个独立、可解码文件|D03 VIS02–03、13|LF MediaCounterexampleTest、QC：重复路径/拼图及损坏像素都须拒绝|PARTIAL|
|R05|已拒风格不得重演，本人修改与 Agent 推测分别记录|D03 VIS09–10；D06 LE05–06|OPS §7、LEARN 私有经验；以两轮稿件和具名反馈验证，不收集私有内容入 Git|DOCUMENTED|
|R06|封面吸引阅读，数据图解释数字；不可互换|D03 CV01–06、VIS01–07|LF PackageTest、QC：拒绝表格封面；封面、摘要与数据图分交，实机裁切和本人审美另验|PARTIAL|
|R07|局部改数字/标题/排版，避免重生成和重复费用|D03 VIS09–11；D04 IG11|QC＋GEN BudgetTest：保留未变动素材指纹；数据改动只重渲染必要图，生成计数不变|PARTIAL|
|R08|数字、币种、单位、分母、计费项、口径、版本一致|D01 RES07–08；D03 VIS04|LF NumberCounterexampleTest：同值错单位/对象、估算冒充实测必须拒绝；可重算示例|PARTIAL|
|R09|本人原创奖励与普通 AI 草稿两路不混；资格不自授|D02 §3.4、WR15–16|COPY §6、LF LongformValidationTest、test_x_post.py：无原创输入拒绝奖励路线，普通稿可交本人改/审|PARTIAL|
|R10|记录实际工时、重做、现金、订阅与未知成本|D06 LE05、08；D04 IG08|OPS §10、GEN ProbeTest、LEARN：实际与估算分开，缺字段不填 0|DOCUMENTED|
|R11|单条 Longer Post 与有标题/封面的 Articles 分别交付|D02 WR01–08；D07 UX04|LF CatalogTest、PackageTest；检查所选原生形态及实际文件，未经同意不替换|VERIFIED_OFFLINE|
|R12|最终正文、来源、封面及内图作为同一版本送人审|D03 VIS16–18；D02 WR19–20|QC＋LF DeliveryLifecycleTest：修改使审核过期；最终文件＋具名认可分开存|PARTIAL|
|LF01|写作前选长内容形式，已指定格式不得改|D02 WR01–08；D07 UX01–05|COPY §1、LF CatalogTest、ROUTE：从自然语言保留所选，权限不明如实报|PARTIAL|
|LF02|六类长文适配中心问题、可读结构、清楚边界|D02 WR09–20|COPY §3–5、LF LongformValidationTest；样稿和人读评阅，不以字段齐全替代|DOCUMENTED|
|LF03|奖励稿需要本人来源与实质表达；普通稿不冒充|D02 §3.4；D07 UX05|COPY、LF、test_x_post.py：无输入/有效输入/普通稿/本人修改/资格未知五类|PARTIAL|
|LF04|先研究签署再写作，不能转借其他题的批准|D01 RES01–06、10–12；D08 GOV04|RESEARCH、LF DeliveryLifecycleTest：缺签/过期/错主题均阻断，不让 Agent 代签|VERIFIED_OFFLINE|
|LF05|主张、数字、边界与研究版本一致|D01 RES06–12|LF FactsVerificationTest、NumberCounterexampleTest：证据引用与数字语义共同复核|PARTIAL|
|LF06|正文和图片都来自相同冻结事实，而非手抄两份数据|D03 VIS04–05|LF MediaCounterexampleTest：核对正文引用、图的 render input 与冻结版本，过期阻断|PARTIAL|
|LF07|Articles 有独立清晰封面，不把数据表当封面|D03 CV01–06|LF PackageTest、OPS §5–6、QC：标题/简短副标题/视觉主体；编辑器检查裁切、本人评审|PARTIAL|
|LF08|尊重已确认偏好，按题材调整而非锁死单色模板|D03 VIS09–10；D06 LE04–06|OPS §7、LEARN、QC：极简、留白；勿大面积霓虹绿、堆卡或廉价发光；本人验小屏|DOCUMENTED|
|LF09|用确定性渲染展示精确数据|D03 VIS05–07、11|LF MediaCounterexampleTest：渲染输入及输出哈希、数值一致；生成图不能当数据|VERIFIED_OFFLINE|
|LF10|多图各有独立职责、位置与 ALT|D03 VIS01–03、14–16；D02 WR08|LF PackageTest：局部章节内图定位，核实际文件清单/权利/说明|VERIFIED_OFFLINE|
|LF11|以同一版本进行图文联合质量审核|D03 VIS16–18；D02 WR19|LF DeliveryLifecycleTest、QC：改正文或图失效；未经本人认可不得声称通过|PARTIAL|
|LF12|单条长帖原生交付，不拆成 Thread|D02 WR02、08|LF PackageTest.test_a_longer_post_packages_one_body：人工发布包，无自动发布|VERIFIED_OFFLINE|
|LF13|Articles 原生交付标题、封面、正文、分节内图及 ALT|D02 WR03、08、20|LF PackageTest、ROUTE：可打开的手工包；真实编辑器能力另验|PARTIAL|
|LF14|长文发布与指标回流不制造已验证状态|D05 OP05–06；D06 LE08–10|LEARN＋LF CLI：同 handle 未证明真实性；以同龄观测、不归因、缺失保留验|PARTIAL|
|LF15|保留单条短帖、Thread 限制与连续逻辑|D02 WR04–05；D08 GOV06|LF CatalogTest/ShortPostRegressionTest、test_x_daily.py、test_x_post.py|VERIFIED_OFFLINE|
|LF16|在有真实问题时试 Poll，不建自动投票系统|D05 OP03–10|OPS §2、11–12：目的/唯一变量/工时/停止条件；无试验时指标 NOT_RUN|DOCUMENTED|
|LF17|有真实素材才用 GIF/短视频；共用视觉和可用素材|D03 VIS08、14；D04 IG15；D05 OP03、07|OPS §2、ROUTE 视频路径、QC：媒体来源与图文一致；视频不用第三条生产线|PARTIAL|
|LF18|Spaces、Community 仅研究场景、成本、启动和停止条件|D05 OP01–04、07、09–10|OPS §2、11–12：需求未验证不得开发管理/自动运营系统|DOCUMENTED|
|LF19|系列组织复用原有机制，各形式按平台原生编辑|D05 OP03–04；D06 LE01–04、07|OPS §2–3、LEARN：同一研究实际复用为另一形式；不复制同行|DOCUMENTED|
|LF20|各形式以工时、现金/订阅额度、返工成本判断是否继续|D05 OP07、09–10；D06 LE08；D04 IG08、11|OPS §10–12、GEN BudgetTest、LEARN：未观测成本不冒充免费|PARTIAL|
|IG01|图文、视频日常入口共用视觉任务，不需记命令|D04；D07 UX01–04、12；GOV01–04|ROUTE＋GEN：显式选 X 的图文/非 X 图文/视频三条入口到同一计划与资产消费|PARTIAL|
|IG02|保留 MiniMax 真实适配、缓存、计费保护、恢复与选择门禁|D04；D08 GOV06、09|GEN＋test_minimax_image.py：退出未授权为零构造/零调用；无真实授权则实调 NOT_RUN|PARTIAL|
|IG03|根据宿主可调用工具探测 Codex，不把 Skill 当工具|D04；D07 UX11|GEN ProbeTest：真实工具不可用时 BLOCKED；探测/计划/执行带同一上下文|PARTIAL|
|IG04|仅用经授权的订阅原生工具或合法受控交接，回收结果和预算|D04；D08 GOV09|GEN：假宿主可跑参数传递及回执；真实可用性和订阅执行仅凭本机/真实任务证据|NOT_RUN|
|IG05|网页端手动交接给本人完整描述、参考/规格、命名与导入位置|D04；D07 UX05、07–09|GEN HandoffTest；人工交接不伪装为已生成，待本人按任务提交文件|VERIFIED_OFFLINE|
|IG06|导入后同一任务恢复；取消、过期授权、重复导入不消费|D04；D07 UX07|GEN ImportTest＋CLI：核对 task/版本/provider/槽位/指纹，恢复状态落盘一致|PARTIAL|
|IG07|每个新生成任务由本人选；缺选择时零构造、零调用|D04；D07 UX05；GOV09|GEN NoSelectionTest、两 CLI：非交互等待；一批授权内不反复问|PARTIAL|
|IG08|明确现金、订阅额度与未知成本，不能将权益称为无限或免费|D04；D06 LE08|GEN ProbeTest / CashBudgetTest；真实费用仅凭回单，未知保持 UNKNOWN|VERIFIED_OFFLINE|
|IG09|不自动改用付费 OpenAI Images API 或其他 Provider|D04；D08 GOV09|GEN PlanTest.test_codex_never_falls_back_to_the_paid_api；不可用返回选择，不做透传|VERIFIED_OFFLINE|
|IG10|授权绑定项目、任务、Provider、内容版本及范围|D04；D07 UX05；GOV09|GEN RequireSelectionTest/ContentBindingTest＋导入、运行时校验；缺摘要也不算已授权|PARTIAL|
|IG11|批准的图片数、轮次、现金/额度边界不超用|D04；D06 LE08；GOV09|GEN BudgetTest/CashBudgetTest；确认未知结果已交付后扣减、并发预算、取消与新内容重授|PARTIAL|
|IG12|不可用、额度不足、取消时如实停；取消结果不再消费|D04；D07 UX07–08、11|GEN PlanTest、导入及 dispatch 状态机：明确待谁、等待什么，不自动走另一条路|PARTIAL|
|IG13|统一资产指纹、来源/权利、完整解码、QC、ALT|D04；D03 VIS13–17|GEN ImportTest、QC、LF PackageTest：所有来源入同一任务，并核对此资产实际用于交付|PARTIAL|
|IG14|防并发/重启/超时重复计费，活跃与未知状态安全停止|D04；D08 GOV09、15|GEN UnknownOutcomeTest/LeaseTest：未知不重试；未证明停止不可清租；人工核实按真实结果结账|PARTIAL|
|IG15|X 和其他图文、视频复用相同视觉任务和资产|D04；D08 GOV01–04|ROUTE＋GEN：默认六平台保持，显式 X 可选；分别给出原始项目消费回执|PARTIAL|
|IG16|自然语言宿主自动发现所需规则和视觉能力|D04；D07 UX01–04、10–12|ROUTE＋OPS：不直接调用底层函数代替“帮我准备一篇 X Articles 长文”真实会话|NOT_RUN|
|IG17|不生成的任务取确定性/现有授权/真实素材，不触发授权费用|D04；D03 VIS05–08；D07 UX06|GEN NoSelectionTest/PlanTest：禁用生成服务后仍能规划、出图并交付|VERIFIED_OFFLINE|
|IG18|如实区分离线可用、真实执行、阻塞、未执行及待人工|D04；D07 UX08、11；GOV16|GEN 状态、ROUTE 回执、下列分层及条件表；真实回执不可由假服务填写|PARTIAL|
## 最小端到端验收：一篇 Articles，20 个节点

本表要求**同一篇、同一私有项目任务**的证据，不拼接不同测试样例。以下记录为整改起点；标记“NOT_RUN”意为无该任务证据，不否定已有单元用例。最终 receipt 应逐项补新候选实情。不得提交真实私稿、图片、个人身份台账或凭据。

|节点|能判定通过的证据|起点|
|---|---|---|
|E01|正常宿主自然语言发起一篇 X Articles，保留请求意图；不是直接调 CLI|NOT_RUN|
|E02|真实一手资料，版本/日期与实算记录；混币种/计费项/分母被拦|NOT_RUN|
|E03|有边界声明、同主题签署、有效原创输入或普通写作路线证据|NOT_RUN|
|E04|完整可读长文，有中心判断、反证、适用边界和独立读者价值|NOT_RUN|
|E05|独立文章封面文件，非统计表截图|NOT_RUN|
|E06|至少一张可解码的确定性数据信息图，取相同冻结事实|NOT_RUN|
|E07|约 400px 预览语义清楚，风格反馈由本人认可，不以像素检查代替|NOT_RUN|
|E08|有生成需求时实际问 Provider、数量、轮次和预算；纯确定性不问|NOT_RUN|
|E09|未经选择无构造、无调用、无消费；不可用不偷偷回退|NOT_RUN|
|E10|返回的图片导入原任务，重开后续做；重复/失效提交不重复占用|NOT_RUN|
|E11|正文、冻结事实和真实图联合审，变更后原审核失效；有本人实际审核|NOT_RUN|
|E12|完整正文、封面、独立内图、ALT、权利出处可打开并对应|NOT_RUN|
|E13|每张正文图关联到具体段落/章节与插入顺序|NOT_RUN|
|E14|可实际用于人工发布的原生交付包，不自动发布|NOT_RUN|
|E15|本人可用的真实 Articles 编辑器检查展示、比例与裁切，未验证不得报 PASS|NOT_CONFIRMED|
|E16|50 个唯一原始 ID 与扩展要求、规则、实现、反例、产物、状态可查|DOCUMENTED：本表上方的 50 行；不等于每项实现|
|E17|同一候选 SHA 复跑旧短帖、Thread 和 MiniMax 门禁回归|NOT_RUN（历史 #266 有离线证据）|
|E18|授权/数量/轮次/并发/重启/超时/取消/重复导入和活跃租约反例|PARTIAL（历史 #266 仍有反例）|
|E19|手工报告与真实验证分开，发布后能入既有台账，缺失真实指标保持缺失|NOT_RUN|
|E20|凭据、真实 Provider、裁切、作品认可与运营数据未验证时明确标出|DOCUMENTED；新 candidate 回执逐项核对|

## L1–L8、范围与停止条件

|层级|通过依据|起点的证据边界|
|---|---|---|
|L1 需求|上表 R 12＋LF 20＋IG 18，50 个唯一 ID；扩展 D 范围和无编号条件单列|DOCUMENTED，索引本身不证明执行|
|L2 规范|权威规则无冲突：X 不作为第三条产线；原生规格/候选限制和实际账号权限分开|PARTIAL；旧 #274 默认六平台是批次选择，不是平台能力禁令|
|L3 实现|从正常入口消费研究/写作/媒体/审核/交付；图文、视频复用而不绕 Bundle|PARTIAL；#266 独立 CLI 与日常入口不是一件事|
|L4 安全|错误数字、损坏图片、权限、额度、并发、失效授权、取消、未知状态、手填 URL 等反例被拒|PARTIAL；需要最终 SHA 的反例与零真实请求证据|
|L5 回归|同一集成候选跑短帖/Thread、MiniMax、图文、视频、审批、计费和受影响套件；核精确 SHA CI|PARTIAL；历史各自绿色不代表合并绿色|
|L6 宿主|真实宿主一句自然语言完成能力发现、正确路由、等待与恢复；记录宿主与结果|NOT_RUN；仅跑 CLI 属 L3/L5|
|L7 产物|已经核过的一篇真实 Articles、封面/数据图/ALT、400px 预览、本人视觉与联合确认|NOT_RUN；自动尺寸/QC 不能代签；实机裁切另列|
|L8 反馈|只有真人发布后才能记真实表现；同龄窗口和真实数据或有解释的缺失，复用既有台账|NOT_RUN；不要求为验收发布，也不把账号增长归功单篇|

**条件性边界**：无授权 MiniMax 实调 NOT_RUN；宿主无可调用 Codex 原生能力标 BLOCKED，可保留受控交接；ChatGPT 网页方式等待本人生成/导入；编辑器比例未实机为 NOT_CONFIRMED；无真实发布与数据为 NOT_RUN。条件豁免只限这些外部动作，不能遮蔽未接通的执行/恢复入口、授权失效、重复计费或虚假的审核状态。运营探索不强制增发、不自动互动；不建 Poll/Spaces/直播/Community 或新数据库。

## 本候选的取证结果

以 [Draft PR #283](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/283) 的最终 head、该 head 的 CI 和 PR 复核记录为准；不得使用 #266/#274 的旧 CI 替代。该候选只移植需要的长文与共用视图实现，复用 #274 的六平台名单，不带入未经整合的独立六平台草稿 Bundle。X 进入图文适配；保留原生 X 权利和人审规则。X 视频归 VIDEO，未宣称 X 视频链在真实平台可发布。

|节点/层级|本轮新证据|仍未证明|
|---|---|---|
|E01 / L6|一条中文自然语言请求由独立 6.2 Astra 宿主读 AGENTS 与原生写作 Skill、选择 Article（普通写作），实际建立 Article 项目记录，检查与打包入口按研究门禁安全停止。|用户设备上的 Codex、Claude Code 或 OpenCode 全程实机体验；有具名签署后的同一任务恢复到最终产物。|
|E02 / E03|同题样例实际读取三个 Git 一手文档、运行隔离 Git 实验并重算。签前研究包和 400px 预览私下交付，canonical research check 为 AWAITING_APPROVAL。|未代签，不创建真实稿件的审稿/发布回执；是否采用草稿内容由本人决定。|
|E04 / E05 / E06 / E07|真实样例有独立封面、确定性数据图和预览，图与计算引用同一份冻结的实验文件。|E04 正文等待签署；E06 的最终稿/正文图联合绑定及 E07 真人视觉未验。|
|E08 / E09 / E10|真实样例走确定性方式不触发 Provider；仿真测试检查无授权零创建、原生可用性变化、合法手工交接及作废/重复导入，并让非 X 图文与视频读取同一仿真任务返回的资产。|用户实际宿主是否暴露 Codex 原生生图未验证；MiniMax 实调 NOT_RUN；网页端真实文件未导入。|
|E11 / E12 / E13 / E14 / E15|合成 Article 候选验证审批失效和人工交付状态；签前样例给出图片角色、ALT、正文插位建议。|签前包不是发布包；真人图文联审、最终正文、真人认可及真实 Articles 裁切（NOT_CONFIRMED）。|
|E16 / L1|50 个唯一原始编号并列出 D01–D08 扩展，保留原适用条件。|不能将索引文档当作每项通过。|
|E17 / E18 / L4 / L5|实际跑过同一集成候选的长文、日常入口、生图权限/并发/进程退出/人工对账、短帖、学习回流、MiniMax 图/视频、图文，审批和视频证据。补齐独立复核指出的原生 Bundle 入口和真实来源分类。|精确候选所对应的 GitHub CI 见 PR；Optional vendor 子模块缺失的用例不能标通过。|
|E19 / L8|同账号 URL 在真实 CLI 的离线样例中仅记录 USER_REPORTED_UNVERIFIED、不写发布时间/指标；台账复用，签前样例给出短帖复用路径。|没有真实发布、同龄表现或人工认可的运营经验。|
|E20 / L2 / L3 / L7|区分真实来源、定向离线反例、宿主启动、产物与真人结果；两条产线、六平台默认批次、X 手工适配及共享媒体去向已落盘。|L7 保持 PARTIAL。最终人审、平台操作与未授权服务均没有执行。|

## #283 复验后的工程收口（用户在本地完成真实写作与生成）

基线是 #283 的 `b8ea63e`；本节证据只对应同一草稿 PR 的后续工程提交和其 CI，不声称已合并。按用户最新范围，不写正式正文、不做真实生成、不代签、不投稿、不发布、不把私人研究包或素材进入 Git。其余任务保持验收门槛，没有降级为可选。

- **IG06/10/12–15、GOV09**：同一媒体门禁在图文/视频验证任务槽、人员授权、撤销、有效回执与可复核字节。Fake Provider 验证任务外目录回退被拒、已知生成图改名与复制也要查原绑定、同字节不重复计数、任务与槽位组合不串档、人工恢复缺文件不计交付、同文件重放不中计，以及交接断点不重复占用预算。未知来源或变换后失去原字节身份的文件不能据此声称有已验证来源。MiniMax 的形状验证保持原来的尺寸限制，按实际请求比例验收；未调用真实服务。
- **RES07–12、VIS04–06/16–18、GOV04/15**：每个证据文件需要锁定 SHA；对应原文落实币种、单位、分母和范围；中文数量纳入口径校对。图表以锁定事实和可重放的本地渲染生成，校验最终实际像素，不认手填值替代。支持锁定字库；签前批准绑定账号、主题和路由，已附 Bundle 同时约束批准的主题、证据和声明范围。旧研究包与原图可以作为来源及视觉参考；使用新候选时需补充新的冻结字段并重出确定性数据图，资料变更后重新审核，不改成默认授权。
- **UX07–09/12、LF14、LE08–10**：原生长文进入日常待办、按唯一同题范围续作、共用唯一身份及现有 CSV；同一台账不覆盖其他记录。URL 仅为人为报告，只有带实际来源与时间的同龄观测才进描述性数据，仍不冒称平台核验或归因。空值不等于零。JSON 留作审计，人工交付另有包含可读正文、各图片和 ALT/插位的 ZIP；测试使用合成数据验证两种形式共用同一事实指纹，不等同于真实样例通过。
- **D05**：保留既有研究、优先级与停止条件；未新增 Poll、Spaces、自动互动、自动发布或私有台账系统。

|节点|本次证据 / 后续责任|
|---|---|
| E01 | 工程入口已验证，无 ID 的唯一匹配续作有离线回归；本人实际宿主实跑留本地。 |
| E02 | 既有真实研究待本人复核；四类数字与源文件漂移用反例验证。 |
| E03 | 仍需本人具名签署；程序缺签或跨账号不放行。 |
| E04 | 正式正文按最新分工留本地，NOT_RUN。 |
| E05 | 既有确定性封面可参考，最终选用文件留本地联审。 |
| E06 | 用合成数据验证渲染像素重放；真实信息图须按新字段重放。 |
| E07 | 既有窄图预览不是真人确认，仍待本地。 |
| E08 | 验证选择/暂停语义；不代选真实服务。 |
| E09 | 假服务反例验证未授权、撤销、无自动回退；实际调用 NOT_RUN。 |
| E10 | 离线验证原槽导入、未知结果、重启、同结果不重复；真实回传留本地。 |
| E11 | 可审查门禁与变更失效有反例；正式图文联审留本人。 |
| E12 | 合成 ZIP 验证正文、对应媒体、ALT与指纹；真实正式稿 ZIP 留本地。 |
| E13 | 验证 Article ZIP 的章内插位；真人确认最终摆放留本地。 |
| E14 | 合成样本可打开人工包；真实包未验，不触发发帖。 |
| E15 | 真实编辑器尺寸/裁切 NOT_CONFIRMED。 |
| E16 | 原始 R12＋LF20＋IG18 及扩展 D01–D08 保持追溯。 |
| E17 | 精确候选的相关离线回归及 CI 见同一 Draft PR。 |
| E18 | 假服务回归覆盖路径、授权、预算、并发、断点、超时、撤销、重复。 |
| E19 | 现有 CSV、来源时间和描述性回流有离线测试；发布、真实观测 NOT_RUN。 |
| E20 | 本地真人、平台、运行与工程证据分层记载；无代签、计费或发布。 |

## 2026-12-20 主线集成复核与剩余证据回填

本轮把 PR #283 与 `main` 重新集成：合并提交 `e8becdc951654903a406a47dad1e487df97b6d26`（树 `0804c5f0f384b8dd1180c3f53e60687d946fcdf2`），集成 `main` @ `1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e`。冲突只出现在 `config/governance/branch-registry.json` 与 `docs/CURRENT-STATE.md`／`docs/CURRENT-STATE.zh-CN.md`：保留 main 的 2026-12-19 快照并登记 Draft #283。该提交的 CI 两次运行（[pull_request 50521686229](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50521686229)、[push 50521681035](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50521681035)）三项必需检查全部 SUCCESS。本地同一树：`dev_check.py --quick`、`check_repo_policy.py` 通过，相关 16 个套件全部退出 0（`x_longform` 92 项中 1 项固定 Linux 字体路径跳过，前回执已用本机 Windows 字体做等效 probe；可选 vendor URL 对照无 vendor 仍跳过）。本轮未调用真实 Provider、未签署、未发布；原工作树修改与 stash 原样保留；Draft 保持。

D05 仅补充影响现有运营决策的外部证据（E12–E16，见 `skills/x-organic-growth-operator/references/creator-practice-research-2026-12-10.md` 与 `content-forms-and-image-production.md` §13）：X API 媒体限额随实际账号 Premium/verified 身份；Buffer 2026 的 X 分形式中位数与互动相关性；Sprout 2026 的 X 时段窗口及冲突；X Help Articles 页直接访问 403 未复核。原 P0–P3 优先级、text-first、单变量与停止条件不变。未新增带可核验原始公开链接的真实创作者个案。

### 原始 50 项实际结果

证据路径：套件源码 `tests/test_*.py`；本轮日志 `.verify-tmp/x-articles-closeout-20261220/logs/<suite>.log`；前轮独立回执 `.verify-tmp/x-articles-acceptance-92315ca4/receipt.md`。

|ID|本轮实际结果|证据路径或剩余证据|
|---|---|---|
|R01|PARTIAL|`test_x_longform.py` 离线分离；同题私有研究包未定位，公开边界回执待 Owner 位置|
|R02|PARTIAL|`test_x_longform.py` 数字/来源反例；真实稿反证与重算待原研究包|
|R03|VERIFIED_OFFLINE|`tests/test_x_longform.py`；logs/x_longform.log|
|R04|VERIFIED_OFFLINE|`tests/test_x_longform.py` 媒体反例；logs/x_longform.log|
|R05|PARTIAL|参考规则可查；两轮同题真实修改与本人反馈未核|
|R06|PARTIAL|`tests/test_x_longform.py` PackageTest；实际封面与编辑器裁切待真实稿|
|R07|PARTIAL|`test_x_longform.py`／`test_image_execution.py` 预算离线；真实返工费用待回流|
|R08|VERIFIED_OFFLINE|`tests/test_x_longform.py` NumberCounterexampleTest|
|R09|PARTIAL|`test_x_longform.py` LongformValidationTest、`test_x_post.py`；本人输入与平台资格未核|
|R10|DOCUMENTED|`content-forms-and-image-production.md` §10；真实工时未记录|
|R11|VERIFIED_OFFLINE|`test_x_longform.py` CatalogTest/PackageTest、`test_x_daily.py`|
|R12|PARTIAL|`tests/test_x_longform.py` DeliveryLifecycleTest；真实联合审未发生|
|LF01|PARTIAL|`test_x_longform.py`／`test_x_daily.py`；同题真实宿主全程未跑|
|LF02|DOCUMENTED|`long-form-writing.md` 六结构；正式稿未核|
|LF03|PARTIAL|`test_x_longform.py`、`test_x_post.py`；本人输入与资格未核|
|LF04|VERIFIED_OFFLINE|`tests/test_x_longform.py` DeliveryLifecycleTest；本人具名签署待 Owner|
|LF05|VERIFIED_OFFLINE|`tests/test_x_longform.py` FactsVerificationTest；实际稿待核|
|LF06|VERIFIED_OFFLINE|`tests/test_x_longform.py` MediaCounterexampleTest；同题数据图待原研究包|
|LF07|PARTIAL|`test_x_longform.py` PackageTest、`content-forms` §5–6；真实封面与编辑器待核|
|LF08|DOCUMENTED|`content-forms-and-image-production.md` §7；约 400px 本人验收未核|
|LF09|VERIFIED_OFFLINE|`tests/test_x_longform.py`（1 项 Linux 字体跳过，前轮 Windows 等效 probe 通过）；真实图待重出|
|LF10|VERIFIED_OFFLINE|`tests/test_x_longform.py` PackageTest|
|LF11|PARTIAL|`tests/test_x_longform.py` DeliveryLifecycleTest；本人联审未发生|
|LF12|VERIFIED_OFFLINE|`tests/test_x_longform.py` 单条 Longer Post 包|
|LF13|PARTIAL|`tests/test_x_longform.py` PackageTest；真实稿/编辑器待核|
|LF14|PARTIAL|`test_x_learning_loop.py`、长文 CLI；真实发布/数据 NOT_RUN|
|LF15|VERIFIED_OFFLINE|`test_x_longform.py`、`test_x_daily.py`、`test_x_post.py`；可选 vendor 对照跳过|
|LF16|DOCUMENTED|`content-forms` §2/11；Poll 实验 NOT_RUN|
|LF17|PARTIAL|`test_x_daily.py`／`test_graphic_workflow.py`；GIF／真实录屏 NOT_RUN|
|LF18|DOCUMENTED|`content-forms` §2/11；Spaces／Community 暂缓|
|LF19|PARTIAL|`test_x_longform.py` 双形式同冻结研究离线；真实系列复用未核|
|LF20|PARTIAL|`test_image_execution.py` Budget/CashBudget；实际成本未回流|
|IG01|PARTIAL|`test_x_daily.py`／`test_graphic_workflow.py`／`test_delivery_gate.py`；正常宿主连续操作未核|
|IG02|VERIFIED_OFFLINE|`tests/test_minimax_image.py`；真实接口 NOT_RUN|
|IG03|PARTIAL|`test_image_provider_route.py`／`test_image_execution.py`；用户宿主真实工具与费额未核|
|IG04|PARTIAL|`test_image_execution.py` 假宿主；实际订阅调用 NOT_RUN|
|IG05|VERIFIED_OFFLINE|`tests/test_image_execution.py` HandoffTest|
|IG06|VERIFIED_OFFLINE|`tests/test_image_execution.py` ImportTest；真实回传 NOT_RUN|
|IG07|VERIFIED_OFFLINE|`tests/test_image_provider_route.py`、`test_image_execution.py`|
|IG08|VERIFIED_OFFLINE|`tests/test_image_execution.py` CashBudgetTest；真实费用未观察|
|IG09|VERIFIED_OFFLINE|`tests/test_image_provider_route.py` 无自动回退|
|IG10|VERIFIED_OFFLINE|`tests/test_image_execution.py` 绑定校验|
|IG11|VERIFIED_OFFLINE|`tests/test_image_execution.py` 数量/轮次/并发预算|
|IG12|VERIFIED_OFFLINE|`test_image_provider_route.py`／`test_image_execution.py`；真实额度不足 NOT_RUN|
|IG13|PARTIAL|`test_image_execution.py`、`test_x_longform.py`；真实交付消费待原任务|
|IG14|VERIFIED_OFFLINE|`tests/test_image_execution.py` 租约/未知结果|
|IG15|VERIFIED_OFFLINE|`test_image_execution.py` 及图文/视频回归；真实项目复用待核|
|IG16|PARTIAL|规则与 CLI 可定位；真实同题宿主会话待原项目恢复|
|IG17|VERIFIED_OFFLINE|`test_image_execution.py`、`test_x_longform.py` 确定性任务不触发生成|
|IG18|PARTIAL|状态区分已落文档与回执；真实证据仍缺|

### 20 个端到端节点实际结果

|节点|本轮实际结果|证据或剩余|
|---|---|---|
|E01|PARTIAL|日常 CLI 与合成宿主记录；同题真实宿主原始请求与恢复待原项目|
|E02|NOT_RUN|原私有研究包与实算原件未定位|
|E03|BLOCKED|等原研究包位置与本人具名签署|
|E04|NOT_RUN|正式可读稿待签署后撰写|
|E05|NOT_RUN|同题最终封面待正式稿|
|E06|PARTIAL|像素重放离线通过；同题冻结源数据图待重出|
|E07|BLOCKED|约 400px 实图与本人认可待正式稿|
|E08|PARTIAL|假服务选择/等待通过；同题是否有生成需求待冻结事实|
|E09|VERIFIED_OFFLINE|无选择零调用、不回退反例；真实调用为零|
|E10|PARTIAL|离线导入/恢复通过；真实回传文件 NOT_RUN|
|E11|BLOCKED|同版图文与事实需本人联合审核|
|E12|NOT_RUN|最终正文、图片、ALT 待正式稿|
|E13|PARTIAL|合成包插位通过；同题最终插位待正式稿|
|E14|PARTIAL|合成手工包通过；真实可打开原生包待正式稿|
|E15|NOT_CONFIRMED|真实账号 Articles 编辑器展示/比例/裁切未核|
|E16|VERIFIED_OFFLINE|50 个唯一 ID 与上表逐项回填|
|E17|VERIFIED_OFFLINE|e8becdc9 CI 三项 SUCCESS；本地 16 套件退出 0；可选 vendor 跳过|
|E18|VERIFIED_OFFLINE|`test_image_execution.py`／`test_image_provider_route.py` 反例|
|E19|PARTIAL|现有 CSV 与缺值规则离线；真实发布与同龄数据 NOT_RUN|
|E20|DOCUMENTED|环境、真实、阻塞、待人工状态区分见本回执|

### L1–L8 实际结果

|层级|本轮结果|依据与边界|
|---|---|---|
|L1|VERIFIED_OFFLINE|50 个 ID 唯一、D01–D08 保留；索引不证明执行|
|L2|PARTIAL|D05 补充 E12–E16；Articles 官方页 403，账号资格以实际结果为准|
|L3|VERIFIED_OFFLINE|16 套件与入口离线通过；真实正常生产任务被原研究包缺失阻断|
|L4|VERIFIED_OFFLINE|上述反例在 e8becdc9 全通过，零真实请求|
|L5|VERIFIED_OFFLINE|e8becdc9 两次 CI 三项必需检查全绿；本地 16 套件退出 0|
|L6|PARTIAL|仅合成宿主与前轮记录；同题真实宿主会话未复跑|
|L7|BLOCKED|原私有项目、签前研究包与既有图片未定位；签署/正式稿/真实包待 Owner|
|L8|NOT_RUN|无真实发布与同龄数据|
