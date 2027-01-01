---
translation_of: docs/GLOSSARY.md
language: zh-CN
translation_status: synced
---

# 术语表

[English](GLOSSARY.md) | [简体中文](GLOSSARY.zh-CN.md)

> X-SuperPlay-ContentOps 高频术语。每个术语一个规范定义。

| 术语 | 定义 |
|---|---|
| ContentOps | X-SuperPlay 可执行内容运营运行时 — 将真实业务工件转化为可追溯、过门禁的 VIDEO、GRAPHIC_TEXT 与 X 多平台交付物 |
| Easel Runtime | 上游运行时 / 技能引擎 — 固定的 Easel 发布版本，提供 TTS、视频合成和 Provider 能力 |
| Upstream | Easel 仓库（ZJU-REAL/Easel），ContentOps 跟踪和适配的来源 |
| Pinned Release | 特定稳定 Easel 版本，锁定在 ```runtime/easel.lock.json``` — 生产运行时 |
| Capability Spike | 验证阶段，测试套餐/计划在实现前是否真能执行某操作 |
| Receipt | 机器生成的证据文件，证明特定操作已执行（如渲染、QC、测试） |
| Golden Sample | 具有已知良好输出的参考项目，用于回归测试 |
| Human Review | 发布前的最终门控 — 必须有人批准输出 |
| Production Ready | 状态指示输出已通过所有自动化门控，等待人工审查 |
| Subscription Key | MiniMax 绑定到订阅套餐的凭据（非 PAYG） |
| PAYG | 按量付费 API 计费 — 在 ContentOps 中显式禁用（```allow_payg: false```） |
| SourceArtifact | 来自真实业务源（仓库、实验、研究）的结构化输入 |
| ContentRun | 针对一个项目的视频生产流水线单次执行 |
| Adapter | 封装上游 Easel 行为而不修改上游代码的模式 |
| dev_check | 统一开发门控：```python scripts/dev_check.py``` — 运行仓库策略、子进程策略、Skill 引用、文档、i18n、测试、空格检查 |
| 分支层 | 只存在于某一个分支上的一批工作。在文档中显式命名，使草稿分支上的功能不会被描述为可用 |
| 集成分支 | 承载已合并代码栈的分支。当 ```main``` 落后于它时，```main``` 就不是"实际在跑什么"的真相 |
| 内容路由分片 | 账号感知内容路由的一个可评审分片（S1–S4），各自带测试单独合并 |
| Skill 引用完整性 | 已安装的 Skill 只能指向本分支确实存在的代码。由 ```scripts/check_skill_references.py``` 对照 ```runtime/content-skill-status.json``` 强制 |
| RECORD_STALE | 检查的失败码：记录中的 Skill 引用现在已存在——该层已落地，而记录没有同步更新 |
| 已声明能力 | ```runtime/skill-registry.json``` 中指向集成分支代码的条目。声明永远不授予执行权 |
| 内容 Skill 状态记录 | ```runtime/content-skill-status.json``` —— 已安装内容 Skill 引用、而本分支不具备的路径清单 |
| Pre-copy Research | 写文案前强制、失败即关闭的预研门禁：一份经签认的 `contentops.precopy-research/v1` 包，包含绑定的 ContentIntent、项目通读、大纲、证据清单与边界，以及 `receipts/precopy-research.json`；签认后修改任一产物即报 `STALE` |
| Creator Grill | Pre-copy Research 之后、动笔之前强制进行的创作者视角访谈门禁：创作者本人的立场、真实经历、取舍与语气以原话记录在 `00_preresearch/creator-grill.md` 并签认；AI 可以发问，但严禁代答或编造 |
| Graphic Delivery Brief | `contentops.graphic-delivery-brief/v1` 根目录 `brief.json`：把图文交付项目绑定到一个平台与账号，记录标题、摘要、正文、封面与配图引用，且 `publish_authorized` 必须缺席或为 false |
| Draft Attempts | 持久化的草稿尝试账本：提交前为平台写入做预留；结果为 `UNKNOWN` 时按平台 + 账号跨运行阻止新尝试（`reconciliation_required`），直到具名人工对账或授权重试 |
| Dual Draft View | 只读的 `contentops.dual-draft-view/v1` 本地运营视图（OSS-04）：按平台与账号对账草稿尝试、回读与人工发布回填，为每行标注 `data_source`，绝不自动重试、联网或写文件 |
| Unified Platform Matrix | 只读的 `contentops.unified-platform-matrix/v1` 视图：把注册表、七个图文平台与六个视频平台合并为 14 行并列出排除平台，标注未登记通道、立即发布风险与未验证声明，不修改任何状态 |
| Content Breakdown | 离线的三层 `contentops.content-breakdown/v1` 契约（OSS-06）：按严格优先级（已提供字幕 → 本地 ASR → 显式授权的 OCR）提取口播转写与画面文字，`model_interpretation` 仅作建议 |
| Diagnostic Bundle | 只读的 `contentops.diagnostic-bundle/v1` 脱敏快照（OSS-05）：汇总健康、门禁、回执与步骤观测摘要，丢弃未知键，脱敏密钥与本机路径，不写文件，缺失的成本或延迟一律记为 `unknown` |
| Paid Lease | 每次可计费 MiniMax 调用前申请的持久 `PaidRequestLease` 预留：跨崩溃保留，只能通过 `scripts/paid_lease.py` 查看或对账，该工具不调用供应商、不发布、不花费 |
| Manual Publish Only | `MANUAL_ONLY` 发布模式：交付包交给真人，只有本人真实发布后才登记真实 URL；没有 API 发帖或自动指标采集 |
| NOT_RUN | 诚实状态：某项验收步骤尚未真实执行；代码存在或离线测试通过永远不能替代真实运行 |
| m5_* 保留原语 | 保留在 `src/contentops/workflow/` 下的八个共享辅助模块 — `m5_pronunciation`、`m5_qc_stage`、`m5_review_stage`、`m5_source_stages`、`m5_storyboard_stage`、`m5_subtitles_stage`、`m5_transaction`、`m5_visual_qc_stage` — 加上 `src/contentops/script/m5_bridge.py`：引擎中立的事务、QC、人审、字幕与分镜辅助；ADR-031 删除 M5 producer 后，历史 `m5_` 文件名仅为导入稳定而保留；它们不是已退役的 M5 流水线 |
