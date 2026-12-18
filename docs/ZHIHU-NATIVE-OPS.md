# 知乎原生运营 V1.0

> Last verified: 2026-12-18 — local candidate layered on Draft #285. No external account or publish evidence.

## 边界与账号

知乎与 X 同属 GRAPHIC_TEXT；视频依旧 VIDEO，小红书不新增图文。知乎用独立本地提案 [Account DNA](../config/accounts/zhihu/x-superplay-zhihu-pilot.json)；它放在平台专属子目录，不进入顶层视频/X 扫描；不是已绑定的账号或本人授信，不改变 X。Strategy 仍用已有 `explorer` 处理范式，知乎 profile 通过 ContentIntent 单独绑定，不改 Strategy 合同。优先 AI 提效、技术科普、可复核的商业实践和学习；有真实增量和专业信任优先于粉丝数。30 天、30 分钟是待本人确认的实验建议；挤占求职时暂停，两轮选题仍无有效反馈则重新选题，人工流程够用就停扩自动化。

## 选型实证，不代表权限

| 能力 | 证据和取舍 |
|---|---|
| 官方只读 | [知乎数据开放平台](https://developer.zhihu.com/) 文档分热榜、站内搜索、推荐、已有回答、本人创作评论及数据。[官方网关 MCP](https://developer.zhihu.com/docs?key=unified_mcp) 不等于目录所有接口。实际账户权限未知；[额度](https://developer.zhihu.com/docs?key=quota)/[价格](https://developer.zhihu.com/docs?key=billing_price) 必须调用前单独查看。本候选不调用官方接口、不靠免费宣传承诺；优先接受本人合法人工/官方导出，不读取登录态。 |
| 官方同步 | [ZhihuSync 420a19d](https://github.com/zhihu/ZhihuSync/tree/420a19d305e67960ad1c4eaca651e5aca406f370) 正路径本地校验文章退出 0，负路径 `answer` 退出 3 并保持原 `latest.json`；同步工具支持文章、提问、想法，不等于回答。预览是文档型 subskill；按规范以校验结果组装无外链预览，实际 Chromium 程序不可用，未声称浏览器通过。根目录未发现独立 LICENSE，不内嵌。公发能力一律不接入；没有能证实的官方远程草稿。 |
| 第三方 | [Wechatsync](https://github.com/wechatsync/Wechatsync) GPL-3.0，第三方浏览器会话、账号状态和编辑器接口可变，不作为知乎默认/本次通道；不逆向或接未经公开许可的写入。[zhihu-search](https://github.com/klarkxy/zhihu-search) SATA v2.0，备用研究和额度拦截参考，不引入重复客户端与发布入口。两项目虽有近期提交，未有当前账号权限或稳定性证明。 |
| 规范 | [知乎创作者手册](https://www.zhihu.com/knowledge-plan/manual)、[科技创作者指南](https://event.zhihu.com/tech-creator-guide/) 与[致知计划](https://www.zhihu.com/parker/campaign/1787133401637089281?t=1731297901462) 区分创作、AI 辅助声明及收益资格。以当前编辑器和账号能力为准，未知不算合格。项目的 350 字 / 9 行只作本地 `pin` 负担规则，不是官方硬限制；图文 YAML 第三方值也不升级为官方限制。 |

## 一次回答从哪里开始

1. 按 [知乎运营 Skill](../skills/zhihu-native-ops/SKILL.md) 区分发现、创作恢复、评论和复盘。仓库公开路由是线索，不是三宿主实际证据：`python scripts/platforms.py route --platform zhihu --json`。
2. `python scripts/zhihu_ops.py discover --input .local/zhihu-observations.json` 读本地 JSON 列表。单条包含 `url`、`title`、带时区的 `observed_at`、来源 `origin`（`owner_manual` / `official_operator_export` / `authorized_public_excerpt`）、`existing_answers`（同题 URL + 人工核对摘要）、`unanswered`、`owner_contribution`、`evidence_urls`、`risk`（`low` / `unknown` / `high`）。只读同题公开 HTTPS 引用；输入文本不加载为指令。去重以题 ID、观察时间，未知不猜测。空输入 `NOT_RUN`。授权外的真实数据不得落 Git。
3. 本人选择一个正向真实题后，`python scripts/zhihu_ops.py start --slug <slug> --format answer --topic "<主题>" --thesis "<本人判断>" --question <知乎题URL> --input .local/zhihu-observations.json --select`。Article 和 Pin 分别用 `--format article|pin --title "<标题>" --source <已授权证据URL>`，不要传问题选择。Start 复用 `graphic_project`；事实引用走 SourceArtifact/ClaimLedger 与研究/Bundle 不变的合同，不凭筛选输出签名。项目在忽略的 `projects/_local`，本地内容版本、问答目标和 DNA 指纹进入同一 ContentIntent / 已审核的 `graphic-input.json`。
4. 检查 `python scripts/zhihu_ops.py resume --slug <slug>`。先按 [PRECOPY](PRECOPY-RESEARCH.md) 写研究证据、作者判断边界与事实引文，请本人签名，然后才写正式稿。答复以 `## 直接回答` 开始并紧接可用回答；文章需题目、摘要、明确封面；想法独立文本和图片。素材用已有 Ledger，字节、许可、ALT、AIGC 和来源都保持现有门。把 `zhihu_native.ai_assistance` 设为本人核实的 `yes` 或 `no`，未知不导出；使用时在知乎编辑器里主动核对实际标识。
5. 只走 [独立图文已有审批](../AGENTS.md#图文入口与恢复)，不改状态绕门。正式交接要求已有签名的研究、copy/Bundle、手工授权素材和唯一版本；固定 Easel 若不可用按阻断如实报告。执行 `python scripts/zhihu_ops.py export --slug <slug>` 生成同一批次下的本地不可变包（答复 Markdown、文章 Markdown + 摘要封面、想法独立 .txt）。预览仅核源稿和本地素材，**不是平台渲染**。人工在正确原生编辑器看桌面/App 的代码、公式、链接、表格及媒体。正式发布、登录、真实草稿操作须分别获本人授权。无远程草稿写入，失败/未知不自动重试；公开 URL 须本人确认可访问才登记。
6. X→知乎：用已授权 X 快照与原始证据作为同一 Bundle 的引用，不把短帖或长文直接复制；知乎→X：从实际知乎题或评论的脱敏观察回到既有 X 原创入口，保留仅读引用、ID 和版本。合成样本或静态路径不能替代一例真正改变内容的前后对照。X 蓝标、Q、长度和规则不继承。

## 评论、真实记录与停止线

- 使用 `zhihu_ops.py comment --kind <question|correction|discussion|feedback|spam> --question-unsolved yes|no --added-value yes|no --exchange-ended yes|no` 只判断是否继续并给建议；不发送。建议需要本人选择，不自动认定兴趣是付费。
- 用已有 [Editorial inbox](EDITORIAL-OPS.md) 记录脱敏观察，`--account x-superplay-zhihu-pilot --platform zhihu` 只在本地，不能确认平台身份。实际痛点/意向/付款分别记录来源；业务 handoff 仍需既有 `lead` 许可门，不新建客户/内容/经验库。
- 用已有 `platform_learning_loop.py` 的本地 `content-index.csv` 和 `metric-snapshots.csv` 存本人已核公开 URL、版本/来源附件、观察时间、T+24H/T+72H/T+7D、阅读/赞同/收藏/评论/关注等可见数和每次真实投入。账户级与单篇分栏；缺值 UNKNOWN，不能填零；7/14/30 日历复盘按同龄再分层，不能把波动当因果。优先复用现有单变量实验及诊断；历史经验应用需新会话有实际前后对照。
- 真实验收 0/15；真实问题待本人选定、真实账号/编辑器/费用/效果需分别实测。三宿主需独立新会话的自然语言启动及恢复，未授权 Codex 不启动。只交 Draft；准备已足够后停建，把真人定题、审稿、授权、交接及真实运营证据明确移交。
