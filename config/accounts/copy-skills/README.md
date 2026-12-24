# Shared Copywriting Skill Cards (`config/accounts/copy-skills/`)

> **图文与视频共用的单一文案规则源（v1）**，与 `config/accounts/style-samples/` 配套使用。
> 初始版本蒸馏自负责人于 2026-12-23 提供的 3 份视频结构与文案参考（`V1_SEED_FROM_USER_REFS`），用于打破“只有黑名单、没有正向叙事骨架”的现状。

## 目录索引

| 规则卡 | 来源 | 核心用途 |
| --- | --- | --- |
| [ade-judgment-card.md](ade-judgment-card.md) | 视频 1（ADE 工具演变） | 判断力表达：三代演变、真伪对照、压缩金句、重心迁移 |
| [tension-narrative-arc.md](tension-narrative-arc.md) | 视频 2（热点科普解说） | 叙事张力骨架：钩子→反差→分层证据→反转→现实收束（严守事实红线） |
| [cognition-list-card.md](cognition-list-card.md) | 视频 3（年度认知书单） | 清单/长文框架：利益相关开篇 + 四拍条目卡 + 诚实短板 + 人味结语 |
| [register-guide.md](register-guide.md) | 调研 + 负责人反馈 | 语体分层：视频口语轨 vs 图文精炼轨 vs 7 平台改编差异 |

## 任务状态清单（Updated 2026-12-23）

### 已完成
- [x] **账号显式选择机制**：写入 `AGENTS.md`（明确账号+主题直接跑；仅给主题不给账号必须先问用户选择）。
- [x] **防内部字段泄漏门禁**：`platform_audit.find_internal_metadata_leaks()`（正文）与 `image_router.find_forbidden_image_labels()`（HTML 封面/图）已生效。
- [x] **HTML 兜底由 Skill 规则卡驱动**：`cover` 绑定 `editorial-light-cover`，无水印、无孤字、静默保留 1:1 安全区。
- [x] **3 份视频提炼为共享写作 Skill 卡**：`ade-judgment-card.md`、`tension-narrative-arc.md`、`cognition-list-card.md` + `register-guide.md`。
- [x] **10 篇公众号参考分类并入库 Few-Shot 样本**：`x-superplay-future-intelligence.json` 与 `x-superplay-1024.json` 已填入 `V1_SEED_FROM_USER_REFS` + `WECHAT_REF_VERBATIM` 样本（已过滤掉官方客服体的《语雀 MCP 安装指南》）。
- [x] **全部 21 条精选本地抖音 AI 参考视频转写 & 金句入库**：使用硅基流动 `FunAudioLLM/SenseVoiceSmall` 完成 21/21 前 3 分钟逐字稿（存 `.local/video-ref-transcripts/`）；已将两批代表性原话（含 `小白debug`、`马克的技术工作坊`、`老宋`、`飞天闪客`、`01研究所`、`帧数燃烧`、`通俗解释`、`柱子哥`、`技术爬爬虾`、`阿川同学`、`木子不写代码`、`陈乔维Justin`、`MyElc`）入库 `VIDEO_REF_SPOKEN`。
- [x] **代码接线（图文轨 vs 视频轨严格分离）**：`style_samples.render_prompt_block(..., track="graphic"|"video")` 与 `scripts/collect_style_sample.py --track` 已生效；`graphic_brief.render_writing_brief_context()` 统一拼装图文 Prompt、平台改编、四张共享 narrative cards 与图文轨 Few-Shot；`prompt-block --project` 写入 source-hash 回执，图文交付门禁检查其新鲜度；`scripts/copy_review.py --check` 继续输出对应轨道的 `style_audit`（图文=`article`，视频=`video`）。
- [x] **拆分独立图文 Prompt 模板 + 7 平台语感改编规范**：新增 `config/accounts/prompts/graphic/`（`x-superplay-future-intelligence.prompt.md`、`x-superplay-1024.prompt.md`、`platform-adaptations.md`）。
- [x] **当前批次 `gaobao-lc-lg-da-20261223` 按新风格重写并同步全套干净视觉**：母稿 + 6 个中文平台完成真正的平台语感分化（无免责声明、无 AI 套话）；`cover-235.png`、`cover-16x9.png` 及 `fig1/fig2/fig3` 全部重渲并经逐张目视验收（清除了旧图底部的 `production_ready: false` / `静态核验`、修复了 `fig1` 页脚裁切与 `fig3` 徽标换行），5 张图 + `.receipt.json` 回执已同步至全部 7 平台（`83 passed`）。
- [x] **视频工作流统一架构梳理完成**：见 `docs/VIDEO-WORKFLOW-ARCHITECTURE.zh-CN.md`（明确复用机制 vs 必须独立的视频特性）。

### 待完成（下一次迭代）
- [ ] **当前批次最终人工签核与草稿推送**：审阅重写后的 `gaobao-lc-lg-da-20261223` 正文与封面 → 一次批量签核中文 6 平台 + X 审稿 → 重跑 7 平台交付打包并推送草稿箱。
- [ ] **建立好稿回流习惯**：每次负责人亲手改好一篇顺眼的稿子，运行 `scripts/collect_style_sample.py add` 沉淀回 `.local/style-samples/`。
- [ ] **视频工作流真实端到端试跑**：选 1 个真实选题走 `scripts/make_content.py run`，补齐 `B站 16:9` vs `抖音 9:16` 微调与视频模板实验台账。
