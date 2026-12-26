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
| WF-16 | WeChatSync 本地扩展可能落后于公开版 | 启动前校验 `manifest.json`，低于 `2.0.11` 或版本无法识别即拒绝启动；本机 `.runtime/wechatsync-ext/manifest.json` 已升级至 `2.0.11`（实账号登录与桥接握手仍待外部实测） | 防静默漂移已修复；本机扩展已到 `2.0.11` |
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

1. 在 WeChatSync 扩展设置中轮换桥接 token，并验证 CLI 与扩展（已升级至 `2.0.11`）连接及各平台登录态；不要把 token 粘贴到日志、文档或聊天中。
2. 首次使用独立 profile `.runtime/juejin-browser` 登录掘金账号，并按 Spec §3/§4 完成授权实账号试点回读验收。
