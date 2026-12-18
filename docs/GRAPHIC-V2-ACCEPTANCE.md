# 图文工作流 V2.0 · 候选验收矩阵

结论：**不返回 OK；工程离线结果与业务验收分开。** 只交 Draft PR。没有真人文章、生图消费、私有记录、真实平台登录/投递或自动发布。所有示例数据、输入和 “Synthetic Reviewer” 仅为离线测试夹具，不是本人批准、真实记录或实时收费证明。

- 取证基线：`main f633d16bc5d03b873ec28db7f047eeffa1033ac9`；[#274](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/274) `551495cea58ad62e607f72a77648fe1f98a6a723`；[#276](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/276) `dada3f3e1e1d9b4b0e2de13588d488f7c19de3b6`；[#283](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/283) `722bf55b284c3a3bd906f0504c86398d3fc227b5`。
- 本矩阵与承载它的 Draft PR HEAD 是同一候选；用对应 PR 的 `head_sha` 和 Checks 核证，不把历史 PR CI 叠加。L1 是实现、L2 是合成/离线、L3 要求通过整体验收并获授权合入、L4 是真实运行、L5 是真实运营价值。因明令不合并，L3 尚未完成。表中 PASS 只授予该行所列层级。
- 运行证据：`python tests/test_graphic_project.py` 以临时项目、合成审批、1×1 PNG、三条测试链接执行 draft 拒绝 → 预览 → 已签审查 → handoff → 六站文件/X 参考 → 同批复跑 → 选择两站。验收断言检查实际输出文件、X 母稿哈希、掘金分类、图片以及头条 HTML/CSDN 代码围栏；不打开发帖站点。其余测试按各行所列文件执行；CI 结论以 PR 同头 Checks 为准。
- 可验证的权威层：`graphic_project.py` 调用 #276 的 Bundle 草稿 builder；原有 `bundle_handoff.py` 拒绝 draft；仓内图文批准沿用 `copy_review.py`，归一化输入/实际素材字节或研究变化使旧批准失效。新层不授予平台账号、发布或付费权限。
- 真正待交付：一篇 Owner 愿意发布的母稿及七平台实物、另两篇稳定生产、实际时长费用与真实反馈。有剩余实测则保留状态，不新增系统。

## G001–G100

| 编号 | 原需求 | 权威实现、调用链与可复核测试入口 | 层/状态 | 已落实内容或差距；无真人证据时如实列明 | 阻断与责任 |
|---|---|---|---|---|---|
| G001 | 只有图文、视频两条主线 | AGENTS.md §1a → README / PRD / ARCHITECTURE；双语静态 | L1/PASS | 双主线与 X 归属已在入口、规格和双语规则对齐。 | 工程：离线证据已存；不提升业务层 |
| G002 | X 纳入图文平台 | config/platforms/graphic-platforms.yaml → graphic_specs.py / delivery_gate.py；test_graphic_platform_scope.py | L2/PASS | X 在图文规格，保留原生；六站桥接拒绝 X。 | 工程：离线证据已存；不提升业务层 |
| G003 | 七个图文平台 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PASS | 六站文件加原生 X 来源文件；不是七站实际交付。 | 工程：离线证据已存；不提升业务层 |
| G004 | 小红书仅做视频 | config/platforms/graphic-platforms.yaml → graphic_specs.py / delivery_gate.py；test_graphic_platform_scope.py | L2/PASS | 仅 VIDEO 注册小红书；图文白名单拒绝。 | 工程：离线证据已存；不提升业务层 |
| G005 | 图文与视频生产解耦 | graphic_project.py → build_bundle_draft() → project/brief；test_graphic_project.py / test_production_gates.py | L2/PASS | 独立 scaffold；图文不会询问视频参数。 | 工程：离线证据已存；不提升业务层 |
| G006 | 公共能力共享 | image_task.py → image_provider_route / image_execution → graphic.package；test_image_execution.py / test_image_provider_route.py | L2/PARTIAL | 复用 Bundle、研究、权利和图像合同；未实跑两条业务线。 | 工程／验收：剩余集成或真实证据 |
| G007 | 保留跨仓职责 | AGENTS.md §1a → README / PRD / ARCHITECTURE；双语静态 | L1/PASS | Strategy、ContentOps、Dev-Workbench、MindVault 职责不变。 | 工程：离线证据已存；不提升业务层 |
| G008 | 不破坏现有能力 | 隔离 worktree → python scripts/dev_check.py → Draft 同树/同头的 Actions；不提供合并结论 | L2/PARTIAL | 相关测试覆盖旧路径；必需 CI/合并按 PR 证据确认。 | 工程／验收：剩余集成或真实证据 |
| G009 | 自然语言启动 | AGENTS.md 图文入口 → CLAUDE.md / content_route.py / graphic_project.py；仅静态/CLI | L1/PARTIAL | 规则与 CLI 已接；真正自然语言宿主发现待盲测。 | 工程／验收：剩余集成或真实证据 |
| G010 | 自动识别任务意图 | AGENTS.md 图文入口 → CLAUDE.md / content_route.py / graphic_project.py；仅静态/CLI | L1/PARTIAL | 业务语义入口、编辑和复盘仍需分别实测。 | 工程／验收：剩余集成或真实证据 |
| G011 | 不需要记忆命令 | AGENTS.md 图文入口 → CLAUDE.md / content_route.py / graphic_project.py；仅静态/CLI | L4/NOT_RUN | 不以显式命令调用冒充盲测。 | Owner／验收：未运行 |
| G012 | 自动复用已有成果 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | 批次与不可变产物可恢复；全流程真实重入未测。 | 工程／验收：剩余集成或真实证据 |
| G013 | 支持指定平台 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PASS | 指定知乎和微博只生成其所选目标。 | 工程：离线证据已存；不提升业务层 |
| G014 | 减少人工交互 | AGENTS.md 图文入口 → CLAUDE.md / content_route.py / graphic_project.py；仅静态/CLI | L1/PARTIAL | 授权与方向等决策仍保留；真实交互次数未计。 | 工程／验收：剩余集成或真实证据 |
| G015 | 降低调用开销 | AGENTS.md 图文入口 → CLAUDE.md / content_route.py / graphic_project.py；仅静态/CLI | L4/NOT_RUN | 未取同任务时间、上下文和调用对照。 | Owner／验收：未运行 |
| G016 | 多宿主可用 | AGENTS.md 图文入口 → CLAUDE.md / content_route.py / graphic_project.py；仅静态/CLI | L4/BLOCKED | Claude Code/Codex/OpenCode 独立新会话无可用授权证据；不消耗用户 Codex 额度。 | Owner／宿主：运行阻断 |
| G017 | 多种选题来源 | content_route.py / EDITORIAL-OPS.md → preresearch.py → content-intent / evidence-list；test_precopy_research.py | L1/PARTIAL | 复用热点、主观选题与成果 intake；真实选题组合待跑。 | 工程／验收：剩余集成或真实证据 |
| G018 | 市场需求导向 | content_route.py / EDITORIAL-OPS.md → preresearch.py → content-intent / evidence-list；test_precopy_research.py | L1/PARTIAL | 已有读者问题与市场信号框架；缺本篇真实读者验证。 | 工程／验收：剩余集成或真实证据 |
| G019 | 内容价值判断 | content_route.py / EDITORIAL-OPS.md → preresearch.py → content-intent / evidence-list；test_precopy_research.py | L1/PARTIAL | 保留内容价值判断；缺真实文章及用户复核。 | 工程／验收：剩余集成或真实证据 |
| G020 | 权威来源研究 | content_route.py / EDITORIAL-OPS.md → preresearch.py → content-intent / evidence-list；test_precopy_research.py | L2/PARTIAL | 签前证据要求及引用留存；缺本篇主张对一手源验证。 | 工程／验收：剩余集成或真实证据 |
| G021 | 事实与观点分离 | content_route.py / EDITORIAL-OPS.md → preresearch.py → content-intent / evidence-list；test_precopy_research.py | L1/PARTIAL | 证据与推断边界在规则；缺真实文章对照。 | 工程／验收：剩余集成或真实证据 |
| G022 | 不虚构第一手经验 | content_route.py / EDITORIAL-OPS.md → preresearch.py → content-intent / evidence-list；test_precopy_research.py | L1/PARTIAL | 禁止伪称亲测；缺真实作者经历与内容审查。 | 工程／验收：剩余集成或真实证据 |
| G023 | 研究结果持久化 | content_route.py / EDITORIAL-OPS.md → preresearch.py → content-intent / evidence-list；test_precopy_research.py | L2/PARTIAL | 可持久化研究文件；未实跑独立会话恢复。 | 工程／验收：剩余集成或真实证据 |
| G024 | 前置研究门禁 | copy_review.py → workflow.copy_review → content_kernel.handoff / graphic.package；test_graphic_project.py / test_bundle_draft.py | L2/PASS | 研究审批原指纹保留，生产写包不再覆盖已签 brief。 | 工程：离线证据已存；不提升业务层 |
| G025 | 独立图文项目 | graphic_project.py → build_bundle_draft() → project/brief；test_graphic_project.py / test_production_gates.py | L2/PASS | 从选题 scaffold 无需视频项目；未冒充实际文章。 | 工程：离线证据已存；不提升业务层 |
| G026 | 唯一权威母稿 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PASS | Bundle、母稿字节与版本绑定到资产/批次。 | 工程：离线证据已存；不提升业务层 |
| G027 | 平台无关内容源 | graphic_project.py → build_bundle_draft() → project/brief；test_graphic_project.py / test_production_gates.py | L2/PASS | Markdown 母稿是输入；HTML 和平台文件为派生。 | 工程：离线证据已存；不提升业务层 |
| G028 | 母稿信息完整 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L1/PARTIAL | 主题、摘要、标签、证据、图片等可表示；无真实样稿完整性审核。 | 工程／验收：剩余集成或真实证据 |
| G029 | 一次研究、多端复用 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | 一个测试母稿出口六站与 X 来源引用；原生 X 改写未实跑。 | 工程／验收：剩余集成或真实证据 |
| G030 | 平台轻量调整 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | 形态差异与平台标签可表达；分平台语义与质量待本人审阅。 | 工程／验收：剩余集成或真实证据 |
| G031 | 旧内容双向复用 | shared_copy.py / x_longform.py → 六站或 X 原生；test_shared_copy.py / test_x_longform.py | L2/PARTIAL | 既有视频转图文与 X 长文入口可测；旧真实素材互用未跑。 | 工程与 Owner：交付或质量证据不完整 |
| G032 | 母稿版本管理 | copy_review.py → workflow.copy_review → content_kernel.handoff / graphic.package；test_graphic_project.py / test_bundle_draft.py | L2/PASS | 当前审批绑定母稿、来源和素材字节，替换后旧产物被拒绝。 | 工程：离线证据已存；不提升业务层 |
| G033 | 高质量原创 | QUALITY-STANDARD.md / GZH/X 编辑规则 → 母稿及真人审查；无真实文章 | L4/NEEDS_OWNER_ACTION | 缺本人愿意发布的文章。 | Owner：实际业务证据阻断 |
| G034 | 标题与 Hook | QUALITY-STANDARD.md / GZH/X 编辑规则 → 母稿及真人审查；无真实文章 | L4/NEEDS_OWNER_ACTION | 标题与 Hook 需真实读者和本人复核。 | Owner：实际业务证据阻断 |
| G035 | 内容结构清晰 | QUALITY-STANDARD.md / GZH/X 编辑规则 → 母稿及真人审查；无真实文章 | L4/NOT_RUN | 没有真实成稿逐段审阅。 | Owner／验收：未运行 |
| G036 | 去 AI 味 | QUALITY-STANDARD.md / GZH/X 编辑规则 → 母稿及真人审查；无真实文章 | L4/NEEDS_OWNER_ACTION | 没有真实文案改写对照。 | Owner：实际业务证据阻断 |
| G037 | 保留个人风格 | QUALITY-STANDARD.md / GZH/X 编辑规则 → 母稿及真人审查；无真实文章 | L4/NEEDS_OWNER_ACTION | 没有本人风格样本授权及验收。 | Owner：实际业务证据阻断 |
| G038 | 技术内容准确 | QUALITY-STANDARD.md / GZH/X 编辑规则 → 母稿及真人审查；无真实文章 | L4/NOT_RUN | 缺真实技术内容复现和核查。 | Owner／验收：未运行 |
| G039 | 按主题控制深度 | QUALITY-STANDARD.md / GZH/X 编辑规则 → 母稿及真人审查；无真实文章 | L1/PARTIAL | 基础形态允许自选深度；缺真实文章验证。 | 工程／验收：剩余集成或真实证据 |
| G040 | 人工最终质量验收 | QUALITY-STANDARD.md / GZH/X 编辑规则 → 母稿及真人审查；无真实文章 | L4/NEEDS_OWNER_ACTION | 真人未审核，禁止模型自评替代。 | Owner：实际业务证据阻断 |
| G041 | MiniMax 生图 | image_task.py → image_provider_route / image_execution → graphic.package；test_image_execution.py / test_image_provider_route.py | L4/NEEDS_OWNER_ACTION | 离线路由/租约测试；无付费授权且未实际生成。 | Owner：实际业务证据阻断 |
| G042 | Codex 生图 | image_task.py → image_provider_route / image_execution → graphic.package；test_image_execution.py / test_image_provider_route.py | L4/BLOCKED | 实际 Codex 生图工具和额度许可未确认；不启动。 | Owner／宿主：运行阻断 |
| G043 | ChatGPT 手动生图 | image_task.py → image_provider_route / image_execution → graphic.package；test_image_execution.py / test_image_provider_route.py | L4/NEEDS_OWNER_ACTION | 有手动提示/导入路径；未获本人生成文件。 | Owner：实际业务证据阻断 |
| G044 | 按任务选择生图方式 | image_task.py → image_provider_route / image_execution → graphic.package；test_image_execution.py / test_image_provider_route.py | L2/PARTIAL | 任务 grant 持久化；真实会话是否只问一次未验。 | 工程／验收：剩余集成或真实证据 |
| G045 | 非生成式素材 | image_task.py → image_provider_route / image_execution → graphic.package；test_image_execution.py / test_image_provider_route.py | L2/PARTIAL | 可用真实截图或本地素材；纯文字走原生短帖，非 X 无图路径未满验。 | 工程／验收：剩余集成或真实证据 |
| G046 | 统一素材身份 | image_task.py → image_provider_route / image_execution → graphic.package；test_image_execution.py / test_image_provider_route.py | L2/PARTIAL | 统一消费素材身份及哈希；没有三来源真实入账证据。 | 工程／验收：剩余集成或真实证据 |
| G047 | 封面和正文图片统一管理 | image_task.py → image_provider_route / image_execution → graphic.package；test_image_execution.py / test_image_provider_route.py | L2/PASS | 封面与正文都验证文件、哈希、ALT、许可与 task 来源。 | 工程：离线证据已存；不提升业务层 |
| G048 | 图片版权与 AIGC | image_task.py → image_provider_route / image_execution → graphic.package；test_image_execution.py / test_image_provider_route.py | L2/PARTIAL | 权利记录与 AIGC 拒绝测试；真实源权利仍由人确认。 | 工程与 Owner：交付或质量证据不完整 |
| G049 | 跨平台图片复用 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | 离线复制受审图像哈希；跨平台裁切及整套显示未实测。 | 工程／验收：剩余集成或真实证据 |
| G050 | 图片导入与展示 | image_task.py → image_provider_route / image_execution → graphic.package；test_image_execution.py / test_image_provider_route.py | L4/NEEDS_OWNER_ACTION | 测试图片可打开，不替代真实文章编辑器显示。 | Owner：实际业务证据阻断 |
| G051 | 高质量视觉表达 | QUALITY-STANDARD.md / GZH/X 编辑规则 → 母稿及真人审查；无真实文章 | L4/NEEDS_OWNER_ACTION | 无真实设计质量验收。 | Owner：实际业务证据阻断 |
| G052 | 符合视觉偏好 | QUALITY-STANDARD.md / GZH/X 编辑规则 → 母稿及真人审查；无真实文章 | L4/NEEDS_OWNER_ACTION | 未获得本人偏好评分或校正。 | Owner：实际业务证据阻断 |
| G053 | 图文卡片渲染 | render_gzh_html.py / render_cards.py / render_article.py → easel.runtime；test_graphic_render.py / test_gzh_runtime.py | L2/PARTIAL | 卡片路径存在；本轮无真实项目卡片渲染。 | 工程与 Owner：交付或质量证据不完整 |
| G054 | 公众号精排 | render_gzh_html.py / render_cards.py / render_article.py → easel.runtime；test_graphic_render.py / test_gzh_runtime.py | L2/PARTIAL | 本地 HTML 可打开；未在真实公众号编辑器确认精排。 | 工程与 Owner：交付或质量证据不完整 |
| G055 | 移动端阅读体验 | render_gzh_html.py / render_cards.py / render_article.py → easel.runtime；test_graphic_render.py / test_gzh_runtime.py | L4/NOT_RUN | 无真实手机宽度截图或阅读复核。 | Owner／验收：未运行 |
| G056 | 复用现有 Easel | render_gzh_html.py / render_cards.py / render_article.py → easel.runtime；test_graphic_render.py / test_gzh_runtime.py | L2/PARTIAL | 复用固定版本运行时定位；本轮无真实渲染签收。 | 工程／验收：剩余集成或真实证据 |
| G057 | 运行时可信 | render_gzh_html.py / render_cards.py / render_article.py → easel.runtime；test_graphic_render.py / test_gzh_runtime.py | L2/PARTIAL | 沿用 pin、validator 和 fallback 门禁；真实启动未验证。 | 工程与 Owner：交付或质量证据不完整 |
| G058 | 真实视觉 QC | render_gzh_html.py / render_cards.py / render_article.py → easel.runtime；test_graphic_render.py / test_gzh_runtime.py | L4/NOT_RUN | 未做视觉验收，不以静态 HTML 担保质量。 | Owner／验收：未运行 |
| G059 | X | make_content.py adapt / x_post.py → x_daily / x_longform；test_x_longform.py / test_x_post.py | L2/PARTIAL | 短帖、Thread、长文保留，母稿绑定参考；原生编辑器未获本人操作。 | 工程与 Owner：交付或质量证据不完整 |
| G060 | 微信公众号 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | 公众号 HTML 和图像文件存在；账号与实际草稿未验。 | 工程与 Owner：交付或质量证据不完整 |
| G061 | 知乎 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | 知乎 Markdown 本地生成；真实编辑器未验。 | 工程与 Owner：交付或质量证据不完整 |
| G062 | CSDN | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | CSDN Markdown 保留代码围栏；真实编辑器未验。 | 工程与 Owner：交付或质量证据不完整 |
| G063 | 掘金 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | 掘金分类/标签记录；桥接不替代人工确认分类填写。 | 工程与 Owner：交付或质量证据不完整 |
| G064 | 今日头条 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | 头条 HTML 规则不同于公众号；实际编辑器未验。 | 工程与 Owner：交付或质量证据不完整 |
| G065 | 微博 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | 微博使用短文摘要；不另建长文适配器。 | 工程与 Owner：交付或质量证据不完整 |
| G066 | 平台真实限制 | config/platforms/graphic-platforms.yaml → graphic_specs.py / delivery_gate.py；test_graphic_platform_scope.py | L2/PARTIAL | 区分官方硬限制/第三方提示；未核实际账号限制。 | 工程与 Owner：交付或质量证据不完整 |
| G067 | 完整交付元数据 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | 摘要、标签、分类、封面、ALT、内容哈希入清单；平台最终显示缺证。 | 工程与 Owner：交付或质量证据不完整 |
| G068 | 按内容选择平台 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | 显式平台选择和越权范围拒绝；内容与受众匹配需实测。 | 工程与 Owner：交付或质量证据不完整 |
| G069 | Bundle 审批 | copy_review.py → workflow.copy_review → content_kernel.handoff / graphic.package；test_graphic_project.py / test_bundle_draft.py | L2/PASS | draft 不可 handoff，手改状态无效，有效具名签后可建。 | 工程：离线证据已存；不提升业务层 |
| G070 | 前置研究审批 | copy_review.py → workflow.copy_review → content_kernel.handoff / graphic.package；test_graphic_project.py / test_bundle_draft.py | L2/PASS | 独立项目保留已签研究；变更后重查。 | 工程：离线证据已存；不提升业务层 |
| G071 | 文案审核 | copy_review.py → workflow.copy_review → content_kernel.handoff / graphic.package；test_graphic_project.py / test_bundle_draft.py | L2/PASS | 沿用文案审核，绑定本地 Bundle 与资产；不并入发布授权。 | 工程：离线证据已存；不提升业务层 |
| G072 | 公共审核复用 | copy_review.py → workflow.copy_review → content_kernel.handoff / graphic.package；test_graphic_project.py / test_bundle_draft.py | L2/PARTIAL | 公共审核机制复用；各平台真正独立审核未验。 | 工程与 Owner：交付或质量证据不完整 |
| G073 | 平台独立审核 | graphic_deliver.py → delivery_gate / current package / per-attempt receipt；test_graphic_workflow.py / test_delivery_gate.py | L4/NEEDS_OWNER_ACTION | 六站与 X 都还缺本人最终平台复核。 | Owner：实际业务证据阻断 |
| G074 | 审核失效 | copy_review.py → workflow.copy_review → content_kernel.handoff / graphic.package；test_graphic_project.py / test_bundle_draft.py | L2/PASS | 测试已批准图片字节变化使旧 handoff 失效。 | 工程：离线证据已存；不提升业务层 |
| G075 | 审批权限隔离 | graphic_deliver.py → delivery_gate / current package / per-attempt receipt；test_graphic_workflow.py / test_delivery_gate.py | L2/PASS | 付费、Bundle/文案、会话、草稿写入、公开发布分开。 | 工程：离线证据已存；不提升业务层 |
| G076 | 完整本地成品 | graphic_offline.py → graphic.package / multichannel / X native input；test_graphic_project.py / test_shared_copy.py | L2/PARTIAL | 六站离线文件可打开，X 只到原生输入，并非可发布七站成品。 | 工程与 Owner：交付或质量证据不完整 |
| G077 | 复用成熟交付工具 | graphic_deliver.py → delivery_gate / current package / per-attempt receipt；test_graphic_workflow.py / test_delivery_gate.py | L1/PARTIAL | 复用 Wechatsync 和 X 原生路径；当前真实账号/编辑器未证。 | 工程与 Owner：交付或质量证据不完整 |
| G078 | 投递项目身份正确 | graphic_deliver.py → delivery_gate / current package / per-attempt receipt；test_graphic_workflow.py / test_delivery_gate.py | L2/PARTIAL | 当前项目包和历史 attempts 绑定项目版本；外部账号身份待验证。 | 工程与 Owner：交付或质量证据不完整 |
| G079 | 外部操作授权 | graphic_deliver.py → delivery_gate / current package / per-attempt receipt；test_graphic_workflow.py / test_delivery_gate.py | L2/PASS | 新入口无具名草稿和会话授权不启动桥接；本轮零网络草稿或发布。 | 工程：离线证据已存；不提升业务层 |
| G080 | 真实平台交付 | graphic_deliver.py → delivery_gate / current package / per-attempt receipt；test_graphic_workflow.py / test_delivery_gate.py | L4/NEEDS_OWNER_ACTION | 未执行外部平台草稿交付。 | Owner：实际业务证据阻断 |
| G081 | 投递结果验证 | graphic_deliver.py → delivery_gate / current package / per-attempt receipt；test_graphic_workflow.py / test_delivery_gate.py | L4/NEEDS_OWNER_ACTION | CLI 输出和 URL 仅作线索；缺人工打开实物。 | Owner：实际业务证据阻断 |
| G082 | 重复草稿保护 | graphic_deliver.py → delivery_gate / current package / per-attempt receipt；test_graphic_workflow.py / test_delivery_gate.py | L2/PASS | 合成重复调用只提交一次，保留同版本同平台结果。 | 工程：离线证据已存；不提升业务层 |
| G083 | 异常及未知结果 | graphic_deliver.py → delivery_gate / current package / per-attempt receipt；test_graphic_workflow.py / test_delivery_gate.py | L2/PASS | 先落未知再调用；未知状态不自动重投。 | 工程：离线证据已存；不提升业务层 |
| G084 | 断点续投 | graphic_deliver.py → delivery_gate / current package / per-attempt receipt；test_graphic_workflow.py / test_delivery_gate.py | L2/PARTIAL | 每个平台保存本地 attempt；真实跨平台中断/恢复未运行。 | 工程与 Owner：交付或质量证据不完整 |
| G085 | 优秀内容研究 | contentops.x.experience / x_learning_loop.py → 私有台账；test_x_experience_ledger.py / test_x_learning_loop.py | L1/PARTIAL | 已有研究与案例入口；本轮无真实选题和新运营数据。 | 工程／验收：剩余集成或真实证据 |
| G086 | 独立研究与互动 | contentops.x.experience / x_learning_loop.py → 私有台账；test_x_experience_ledger.py / test_x_learning_loop.py | L1/PARTIAL | 原有互动不变；无需为了研究执行互动；独立宿主未验。 | 工程／验收：剩余集成或真实证据 |
| G087 | 经验持久化 | contentops.x.experience / x_learning_loop.py → 私有台账；test_x_experience_ledger.py / test_x_learning_loop.py | L2/PARTIAL | 已有私有经验台账离线可读写；未读本人数据。 | 工程／验收：剩余集成或真实证据 |
| G088 | 经验去重及纠错 | contentops.x.experience / x_learning_loop.py → 私有台账；test_x_experience_ledger.py / test_x_learning_loop.py | L2/PARTIAL | 旧去重、更正和停止保护保留；没有实际账号反馈样本。 | 工程／验收：剩余集成或真实证据 |
| G089 | 按任务召回经验 | contentops.x.experience / x_learning_loop.py → 私有台账；test_x_experience_ledger.py / test_x_learning_loop.py | L2/PARTIAL | 现有召回选择接口；没有真人会话输出对照。 | 工程／验收：剩余集成或真实证据 |
| G090 | 真实应用效果 | contentops.x.experience / x_learning_loop.py → 私有台账；test_x_experience_ledger.py / test_x_learning_loop.py | L4/NOT_RUN | 没有跨新会话复用导致真实文案改变的证据。 | Owner／验收：未运行 |
| G091 | 真实发布记录 | metric_windows.py / x_learning_loop.py → 同龄、分身份；只读合成不是真实运营 | L5/NOT_RUN | 没有人工发布；未登记 PUBLISHED。 | Owner／验收：未运行 |
| G092 | 同口径指标 | metric_windows.py / x_learning_loop.py → 同龄、分身份；只读合成不是真实运营 | L5/NOT_RUN | 24h/72h/7d 实值未知，不填 0。 | Owner／验收：未运行 |
| G093 | 正确统计身份 | metric_windows.py / x_learning_loop.py → 同龄、分身份；只读合成不是真实运营 | L5/NOT_RUN | 缺真实账号/原创/回复的同口径证据。 | Owner／验收：未运行 |
| G094 | 生产与运营成本 | metric_windows.py / x_learning_loop.py → 同龄、分身份；只读合成不是真实运营 | L5/NOT_RUN | 未测真实工时、成本，不虚造；零本轮调用不等于生产零成本。 | Owner／验收：未运行 |
| G095 | 数据诊断与实验 | metric_windows.py / x_learning_loop.py → 同龄、分身份；只读合成不是真实运营 | L5/NOT_RUN | 无真实实验基线和观察，不能判断策略有效。 | Owner／验收：未运行 |
| G096 | 反馈回流与停止开发 | metric_windows.py / x_learning_loop.py → 同龄、分身份；只读合成不是真实运营 | L5/NOT_RUN | 无实际运营反馈；新增开发应由真实阻断或反馈驱动。 | Owner／验收：未运行 |
| G097 | 付费调用安全 | image_task.py → image_provider_route / image_execution → graphic.package；test_image_execution.py / test_image_provider_route.py | L2/PARTIAL | 离线测试校验付费护栏及未知结果；无实付调用。 | 工程／验收：剩余集成或真实证据 |
| G098 | 隐私与资产保护 | copy_review.py → workflow.copy_review → content_kernel.handoff / graphic.package；test_graphic_project.py / test_bundle_draft.py | L2/PARTIAL | 本地数据不入 Git、只使用合成测试；真人账号和私有素材未读取。 | 工程／验收：剩余集成或真实证据 |
| G099 | 工程治理与真实代码一致 | 隔离 worktree → python scripts/dev_check.py → Draft 同树/同头的 Actions；不提供合并结论 | L2/PARTIAL | 本表与最终 Draft 头/CI 对齐；用户禁止合并，L3 未完成。 | 工程／验收：剩余集成或真实证据 |
| G100 | 真实生产可用性 | metric_windows.py / x_learning_loop.py → 同龄、分身份；只读合成不是真实运营 | L5/NEEDS_OWNER_ACTION | 首篇及另外两篇、35 格、真实发布数据/费用均未交付。 | Owner：实际业务证据阻断 |

## S01–S30

| 场景 | 证据层、状态与差距 |
|---|---|
| S01 | L2 PARTIAL：独立 scaffold/审批/本地包；未使用真人母稿 |
| S02 | L4 NOT_RUN：热点到真实稿件 |
| S03 | L4 NOT_RUN：真实项目/学习成果到创作 |
| S04 | L2 PARTIAL：test_shared_copy.py 合成视频复用 |
| S05 | L4 NOT_RUN：现有 X 研究扩展真实稿件 |
| S06 | L2 PASS：单合成母稿产生六站可打开文件 |
| S07 | L2 PARTIAL：同版本 X 引用包，非实际 X 原生编辑交付 |
| S08 | L2 PARTIAL：既有 X 入口测试，实际独立会话未验 |
| S09 | L2 PASS：知乎/微博限定 |
| S10 | L4 NEEDS_OWNER_ACTION：实际 MiniMax/授权 |
| S11 | L4 BLOCKED：无已核准可用 Codex 生图 |
| S12 | L4 NEEDS_OWNER_ACTION：本人生成并导入 |
| S13 | L4 NOT_RUN：真实程序化图表和截图作品 |
| S14 | L2 PARTIAL：X 文本路径；非 X 图文纯文字工作流未验 |
| S15 | L4 NEEDS_OWNER_ACTION：编辑器和移动端 |
| S16 | L2 PARTIAL：合成母稿/素材身份变化拒绝；未查全平台历史版本 |
| S17 | L4 NOT_RUN：单站独立改稿影响真实验证 |
| S18 | L2 PASS：draft 拒绝正式 handoff |
| S19 | L2 PARTIAL：具名合成审批后进入 handoff，不代表正式生产可用 |
| S20 | L2 PASS：未清权图片/封面拒绝 |
| S21 | L2 PARTIAL：固定核验入口；未在真正运行宿主复验 |
| S22 | L2 PASS：回执/未知不自动重投 |
| S23 | L2 PARTIAL：离线批次与每站 attempt 恢复，真实平台未测 |
| S24 | L4 NEEDS_OWNER_ACTION：六站真实草稿 |
| S25 | L4 NEEDS_OWNER_ACTION：X 原生编辑器 |
| S26 | L4 BLOCKED：三宿主未独立盲测 |
| S27 | L4 NOT_RUN：跨会话真实经验用于改稿 |
| S28 | L5 NOT_RUN：真实发布数据 |
| S29 | L5 NOT_RUN：真实实验纠错 |
| S30 | L2 PARTIAL：相关离线回归；真实 X 与视频生产未运行 |

## 七平台真实交付 0/35

| 平台 | 内容合格 | 素材正常 | 本地预览（真实文章） | 真实交付 | 人工验收 |
|---|---|---|---|---|---|
| X | NEEDS_OWNER_ACTION | NOT_RUN | NOT_RUN | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |
| 微信公众号 | NEEDS_OWNER_ACTION | NOT_RUN | NOT_RUN | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |
| 知乎 | NEEDS_OWNER_ACTION | NOT_RUN | NOT_RUN | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |
| CSDN | NEEDS_OWNER_ACTION | NOT_RUN | NOT_RUN | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |
| 掘金 | NEEDS_OWNER_ACTION | NOT_RUN | NOT_RUN | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |
| 今日头条 | NEEDS_OWNER_ACTION | NOT_RUN | NOT_RUN | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |
| 微博 | NEEDS_OWNER_ACTION | NOT_RUN | NOT_RUN | NEEDS_OWNER_ACTION | NEEDS_OWNER_ACTION |

## 运营 R01–R124 追溯

以既有《ContentOps-R01-R124-20261217.txt》原编号和独立证据为准。以下保留完整编号区间的业务交集，不复制原私有报告，不以 G 编号覆盖 R，不重新验收本轮范围外的互动运营。

| 原范围 | 图文关联／保留责任 |
|---|---|
| R01–R10 | MindVault 的认知与感悟；保留跨仓边界，G007 |
| R11–R19 | 研究、原创、作者经验及人审，G017–G040、G085、G089–G090 |
| R20–R27 | X 互动与独立研究保留现有规则，G059、G085–G086；不自动执行 |
| R28–R35 | 案例研究、因果与证据口径，G018–G023、G085–G086 |
| R36–R53 | 私有经验保存、召回、证据与反证，G087–G090、G098；本轮不读取真人记录 |
| R54–R62 | 真实发布及同龄账号指标，G091–G094；缺值 unknown |
| R63–R76 | 诊断、单变量、证据回流和停止扩建，G095–G096、G100 |
| R77–R84 | 自然语言、效率和使用体验，G009–G016；独立宿主未验 |
| R85–R95 | 决策分工、复用、权威来源与隔离工作区，G001–G008、G099 |
| R96–R104 | 私有位置、版权、凭证和授权边界，G046–G048、G075、G079、G097–G098 |
| R105–R116 | 完整需求证据、集成、真实 CI 与不把离线当运营，G008、G015–G016、G099–G100 |
| R117–R124 | 不唯代码数量、只由业务证据驱动、停止工程扩张，G096、G099–G100 |

### 移交顺序

选一篇真实、本人愿意发布的母稿，授权并签署适用范围，先看本地六站成品和 X 原生引用；逐平台实测裁切、摘要、分类、代码、链接、图片与移动端。X 只由本人进入原生编辑器。正文定稿后才记录真正打开的草稿；只有本人发布才采集同龄 24h/72h/7d 自愿提供的指标。三个宿主单独盲测，记录准确版本、候选 SHA、脱敏输入和输出。不合并，不自动操作账号。
