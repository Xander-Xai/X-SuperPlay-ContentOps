# 图文工作流审查整改清单（2026-12-24）

## 审查范围

覆盖选题与日计划、预研与 creator-grill、平台稿件、单稿及批量 copy review、七平台交付入口、图片上传与回读、草稿防重、平台规格和 CI。代码路径与自动化测试已核；没有登录真实平台或发起实际草稿提交。

## 问题与处置

| ID | 原发现 | 处置 | 状态 |
| --- | --- | --- | --- |
| WF-01 | creator-grill 只写在 Agent 规则里，漏做不会被程序拦 | 新日计划和新生成的图文 brief 显式标记 `creator_grill`；日计划、copy-review 单稿/批量审批、图文上游交付门禁检查签字。回执绑定可复算的研究产物 SHA，支持研究与稿件同批 co-sign；旧 brief/日计划不因缺少 grill 标记失效 | 已修复 |
| WF-02 | `--require-upstream-review` 默认关闭，未绑定项目会静默绕过 | 当前图文 brief schema、已有预研目录、X `posts/*.json` 和明确绑定会自动启用；历史无绑定项目仍可显式 `--require-upstream-review` | 已修复 |
| WF-03 | `copy_review --batch` 排除 X | X 纳入活动目标、稿件指纹、风格/链接检查和批量回执；增加回归测试 | 已修复 |
| WF-04 | 风格检查和参考链接一致性只在部分入口运行 | 单稿/批量 copy review 与图文上游门禁检查内部元数据泄漏和母稿 URL 丢失；主观风格提示仍留在审稿报告中 | 已修复 |
| WF-05 | 入口多、旧入口仍可能被误用 | `graphic_deliver.py` 保持 fail-closed 并标为废弃；七个平台继续使用各自交付入口。批跑新增 `--manifest`，直接消费日计划，不再要求手工拼接平台目录 | 已修复；保留兼容入口 |
| WF-06 | 批跑 stdout 混入每个平台完整输出，难以解析 | 单个平台输出隔离，batch stdout 保持单一 JSON 回执 | 已修复 |
| WF-07 | 微博正文一级标题、代码、表格会裸露 | renderer 补齐标题、代码块、行内代码、表格解析，并转义代码文本 | 已修复 |
| WF-08 | 微博正文内联图未预上传，桥接器可能静默裂图 | 执行前预上传全部正文图，失败即停；另写 CDN URL 版上传 HTML，保留源文件指纹 | 已修复 |
| WF-09 | CSDN Markdown 表格在移动端过窄/折行 | 继续向 WeChatSync 发送 Markdown，但将表格先转成移动端纵向字段文本；正文图片回读限定在文章容器 | 已修复 |
| WF-10 | 知乎原生 HTML 表格移动端显示不稳 | 上传 HTML 将表格线性化为字段段落/列表；回读检查要求无残留表格与原始 pipe table | 已修复 |
| WF-11 | 知乎图片数漏计、CSDN 图片数虚高 | 知乎只扫正文/编辑器容器，兼容私有图片域并要求数量达到上传预期；CSDN 只数文章容器图片且排除头像/Logo | 已修复；未做真实账号回读 |
| WF-12 | 防重记录只能手动移走，无法安全重试 | 新增 `scripts/draft_attempts.py supersede`；操作者必须具名说明并确认平台无草稿，授权一次性消费，旧记录保留、重试记录追加 | 已修复 |
| WF-13 | 新测试未纳入 CI | 批跑、review link、browser runtime、image router、统一 gate、creator-grill、WeChatSync 版本和防重重试测试纳入 CI | 已修复 |
| WF-14 | 知乎配置把手工原生稿格式和桥接上传格式混为一谈 | `native_format: markdown` 表示离线/人工稿；新增 `sync_input_format: html` 表示脚本实际交给 WeChatSync 的 HTML；测试锁定两者语义 | 已修复 |
| WF-15 | 掘金和 WeChatSync 共用 Chromium profile，不能并发 | 掘金默认改用 `.runtime/juejin-browser`，WeChatSync 保留自己的 profile；首次使用新 profile 需要在掘金账号重新登录 | 代码已修复；新 profile 尚未实机验收 |
| WF-16 | WeChatSync 本地扩展可能落后于公开版 | 启动前校验 `manifest.json`，低于 `2.0.11` 或版本无法识别即拒绝启动；当前本地 manifest 是 `2.0.9`，需从官方渠道更新后才可使用桥接交付 | 防静默漂移已修复；本机扩展更新待执行 |
| WF-17 | 曾有桥接 token 截图暴露风险 | 本次没有读取、复制或记录 token。需要在 WeChatSync 设置中轮换 token，并更新本地 CLI/扩展连接 | 外部凭据操作待完成 |

## 验收复核补充修复（2026-12-24）

逐项验收时额外发现并修复了 5 处隐患：

1. `scripts/copy_review.py` `--batch` 在 manifest 未显式写 `required_gates: ["creator_grill"]` 时引用了未导入的 `graphic_brief` 与未定义的 `_read_json`（会触发 `NameError`）；已补齐导入、安全 JSON 读取，并同时检查共享 `research_project` 是否存在 `creator-grill.md`/回执，新增回归测试。
2. `src/contentops/platforms/csdn_delivery.py` `prepare_csdn_sync_markdown` 线性化表格时未跳过代码块围栏，代码块内以 `|` 开头的文本会被误转；已改为跟踪 `in_fence` 并补回归测试。
3. `src/contentops/platforms/csdn_delivery.py` 与 `scripts/zhihu_deliver.py` 的回读正文容器原先使用逗号拼接 `querySelector(...)`，在 CSS 中按文档顺序而非选择器优先级返回（CSDN 分栏编辑器可能先命中 `.editor__inner` 源码区）；已改为按优先级数组逐项匹配。
4. `scripts/weibo_deliver.py` 预上传正文内联图时原先只读取 `brief.images`，若 `article.md` 中存在未在 `brief.images` 列出的本地图片会绕过预上传；已补充扫描 `article.md`（跳过代码块围栏）并与 `brief.images` 去重，补回归测试。
5. `src/contentops/platforms/draft_attempts.py` 在 Windows 深路径下 `retries/<32位id>/confirmed.json` 会触发 `MAX_PATH`（248/260 字符限制）导致重试记录创建失败；已增加 Win32 扩展长度路径 `_fs_path()` 支持。

## 验证

测试覆盖 renderer、图片预上传映射、知乎/CSDN回读范围、creator-grill 状态与 stale 检查、X 批审、日计划 manifest 批跑、一次性 retry、扩展版本门禁和 CI wiring。真实平台登录、草稿回读、扩展升级及 token 轮换不在离线测试可验证范围内。

## 尚需外部完成的两项

1. 将本机 WeChatSync 扩展从 `2.0.9` 更新到官方商店当前版（当前公开基线 `2.0.11`）；在此之前交付脚本会 fail-closed。
2. 在扩展设置中轮换桥接 token，再验证 CLI 与扩展连接。不要把 token 粘贴到日志、文档或聊天中。

## #419 后的图文主链复验（基线 fb86ce73）

**判定口径。** 同一目标只保留一套会写真实草稿的策略；批次、账号路由和 Studio 可以是不同视图，本地打包、平台草稿回读、人工发布登记不是三套等价的“交付成功”。未合草案（包括 #367、#420）不能作为 main 能力。保留外部资产和 Git 历史，不因入口过时而删用户项目。

| 起点或断点 | 权威路径 / 本轮修复 | 仍不可宣称 |
|---|---|---|
| 选题、预研、本人表达 | 新项目走 daily manifest、creator-grill、预研和 copy review；旧稿按已有兼容边界处理 | 宿主实际发现、本人的内容质量审核 |
| 旧公众号账号索引 | 改指向仓内日计划、brief 和 gzh_deliver，移除四条外部脚本制作指令 | 读取旧索引不代表公众号已投递 |
| Studio、共享项目与真实目标 | 查实际 Bundle 的绑定/版本和目标，复用 offline proof；文件变化或目标不符不能完成。停止默认打包 X/公众号 | 离线包不是平台草稿 |
| 素材与权利 | 日计划、素材选择、视觉审核以及 CSDN/知乎下游适配共用正文图片语义；示例代码不触发配图生成；知乎同步用 Markdown 不改写示例中的相对路径，显式封面/正文实图仍需查核 | 看见图片引用不等于版权或真人目审通过 |
| 审稿与成品签字 | 七个 adapter 绑定本目标、审稿摘要和实际本地成品字节；batch 唯一收据位置、逐目标交接和运营视图使用同一判定；失败、未知、错号、旧版或文件变化都不能签；当既有单稿/批次审核没有足够的素材指纹时只保留记录，须重新审核 | batch 通过不是成品已验；旧未绑定回执需核实，不能擅自重发 |
| 平台差异 | X 手动包；公众号 gzh_deliver 调用内部官方草稿传输；知乎/CSDN/头条/微博保留各自格式与回读，按既有 WeChatSync 适配；掘金保留专用适配。小红书不进入图文 | 不引入逆向路径、不将任一平台升级为已实投 |
| 真实运营 | 只在真人发布后登记；运营视图只读。24h/72h/7d 复盘绑定原始指标摘要，数值变更需要重签 | 本次未登录、未调用帐号、未投递草稿、未发布或读取运营私有数据 |

本轮针对的是**运行旁路**而不是 Git 分支数量。已吸收的读取、兼容和平台原生转换均保留；明确替换失效的引导、移除重复回执判定，阻断低层独立写入口。未让版本未知的成品重新获得许可。真实账号原生编辑器、移动端、本人视觉和最终发布的验收仍需单独记录。

方法参考：[Dev Workbench](https://github.com/Xander-Xai/X-SuperPlay-Dev-Workbench) 的唯一主流程与分层验收原则，以及 [CommonMark 的代码字面量语义](https://spec.commonmark.org/0.31.2/#code-spans)。没有引入新的解析器或工作流框架；复杂方言不因此声称完全兼容。
