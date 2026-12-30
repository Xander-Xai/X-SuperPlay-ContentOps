---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
---

# #550 视频链路解耦与引擎对照实验设计（2026-12-31 重做版）

> 权威口径：本文件是 Round 1–3 的实验设计。与 2026-12-30 的旧报告冲突时，以本文件的**方法**为准（旧报告的实测值可作历史证据引用，选型结论可推翻）。

## 0. 上一轮为什么被否（事实依据取自 2026-12-31-fi-engine-handoff.md）

1. **基准没确认**：找不到用户认可的那条“定时 Codex 成片”的身份（文件/SHA），用 v4.2 临时对照代替，却仍写下了主链建议。
2. **没有跨引擎对照**：8 个候选里只有 HyperFrames 真跑了完整候选；“选择”实际是“只有它能跑”，不是“它更好”。
3. **链路仍绑死引擎**：账号 DNA `motion_profile.backend` 默认 `huashu-art-motion`；`resolve_motion_backend` 里 DNA 压过 intent；`MOTION_CHOICES`/`KNOWN_BACKENDS` 硬编码；换引擎要改配置/代码或触发 `MOTION_DNA_CONFLICT`。
4. **实验顺序反了**：先定链路再拍片；只做了一个账号一段（未来智能 FIFO），1024 没做。
5. **只做了同引擎版式消融**（hold/replace、v1→v3），没回答「问题在引擎、模板、适配器还是分镜」。

## 1. 规则（本轮硬约束）

1. **先解耦**：先把视频管线从任何引擎/合成器上拆下来；引擎是插拔项；任何引擎都不能是默认或强制项。
2. **不预设立场**：不先定 Easel+Remotion、Easel+HyperFrames 或任何组合。Easel v0.3.0 / v0.2.1 / Huashu Art Motion / Huashu Motion / Remotion / Manim / Motion Canvas / HyperFrames / 现行 Pillow+FFmpeg 全部是平等候选；现行合成器与默认后端也可退役。也允许引入新方案。
3. **研究先行**：每个引擎在测试前，必须先调研对应官方仓库、版本/文档、公开案例，并补充 YouTube / B站 / 抖音等平台可核验的创作者最佳实践；写成调研笔记并注明哪些是厂商自述、社区经验、自己实测。
4. **控制变量**：对拍固定同一旁白、素材、核心论点、画幅、字幕语义（同一字幕文本与时间码）。
5. **观感说话**：360px 下先静音看，再带声看整片；逐秒标注「看不懂 / 丢焦点 / 像翻 PPT / 素材显假 / 字幕压画面」。技术指标与导出成功只用于核验链路。
6. **没证据写 NOT_RUN**，不伪造、不推测数据。
7. **按 Matt 链**：假设清单 → 拷问 → spec → 纵向切片票 → implement；先规划后改生产代码；无人值守时把待拍板项写入文档，不因等待回答而停住。

## 2. 假设清单（先验证再扩展）

| # | 假设 | 证伪方式 | 时点 |
|---|---|---|---|
| H1 | 用户认可的“定时 Codex 成片”可定位到具体 MP4（路径/SHA/出处） | 找不到就标「缺失证据」，用可核验的 v4.2 作临时对照并写明非基准 | Round 1 开头 |
| H2 | 上一轮成片难看的主因在模板/分镜/素材（或分镜脚本），不在引擎 | 同一分镜（同一数据/旁白/字幕语义）交两个引擎 → 若两者观感接近且都难看，归因模板/分镜；若某引擎明显更好，归因引擎 | Round 1 |
| H3 | 解耦后的管线可**不改代码**切换引擎（≥2 个引擎直接跑同一 shot spec） | 换引擎仍需改代码、被 DNA 阻止或报 MOTION_DNA_CONFLICT → 假设不成立 | Round 1 |
| H4 | “连续画布”类引擎（HyperFrames/Remotion/Manim/Motion Canvas）比拼接式（Easel/FFmpeg 拼接）更能消除翻页感 | 同题材连续段在两类链路的 360px 观感 + 5fps MAD 近静止对比 | Round 1–2 |
| H5 | 缺依赖/运行时缺失在正确环节明确报错，不会悄悄换路 | 干净 worktree 或缺依赖下跑正常入口 → 看报错点 | Round 1 |
| H6 | 两个账号各有最佳引擎/组合（可能不同） | 两账号正面对拍 | Round 1–3 |
| H7 | 现有账号 DNA 里的视觉约束（调色/安全区/字号/字幕语义）与引擎选择可以分开 | 解耦后同一 DNA 约束在 ≥2 引擎上仍能表达 | Round 1 |

## 3. 解耦规格（to-spec）

### 3.1 引擎中立的输入/输出

- **输入（与引擎无关）**：`brief / script / shots / narration / subtitles / assets / claims`。
- **shot spec（引擎中立字段）**：`shot_id, start_ms, duration_ms, text, data/model, assets, caption_events, palette, safe_area, visual_goal, evidence_refs`。
- **引擎契约**：
  - `probe(engine) -> {available, version, runtime_facts, note}`
  - `render(shot_spec, out_dir, engine_opts) -> receipt{engine, version, frames, duration, sha256, command, timing, warnings}`
  - `compose(clips[], audio, subtitles, out) -> receipt`（合成器同样可插拔）
- **引擎注册表**：可扩展（内置 adapter + 外部 CLI/adapter），列表不再是“准入门槛”。

### 3.2 要拆掉的绑定（代码落点）

- `config/accounts/*.json` 的 `visual.motion.motion_profile.backend`：不再作为默认/强制（DNA 只保留视觉约束：调色、安全区、字号、字幕语义）。
- `src/contentops/workflow/motion_backend.py::resolve_motion_backend`：显式选择（项目/实验）优先；**DNA 不得压过显式选择**；无选择时不替用户决定（或交给实验配置）。
- `scripts/production_gates.py::MOTION_CHOICES`、`src/contentops/media/animation_backend.py::KNOWN_BACKENDS`：不再硬编码白名单决定谁能上场；未注册引擎报 `ENGINE_UNKNOWN` 而不是被 DNA 拒绝。
- `src/contentops/workflow/m5_account_dna.py::_select_motion_backend` / `m5_motion_stage`：允许任意已注册引擎逐镜使用；去掉 `MOTION_DNA_CONFLICT` 一类硬绑定。
- 所有 adapter 输出统一 receipt（引擎、版本、输入哈希、命令、耗时、帧数、SHA），便于同口径对照。
- 相关测试同步更新并在报告里说明（哪些断言随新契约改）。

### 3.3 明确不做

- 不在本轮取消既有安全/授权门（付费、发布、人审、权利）。

## 4. 引擎候选（平等）

Easel v0.3.0、Easel v0.2.1、Huashu Art Motion、Huashu Motion、Remotion、Manim、Motion Canvas、HyperFrames、现行 Pillow+FFmpeg（v4.x 那条）；允许补充其它新方案（如纯 FFmpeg/HTML 等）。
**每个引擎：先调研 → 写调研笔记 → probe → 同题对拍 → 打分。**

## 5. 单引擎测试协议（每引擎相同）

1. **调研**：官方 repo/版本/文档 → 公开实践（YouTube/B站/抖音/博客/社区）→ 输出「最佳实践做法 + 最小可跑配方 + 已知坑 + 来源」。
2. **probe**：版本、运行时、浏览器、字体、依赖；缺失写明 `NOT_RUN` 原因。
3. **同题对拍**：同一代表段（同一 shot spec / 同一数据与旁白字幕）渲染；记录命令、耗时、帧数、SHA。
4. **360px 复核**：静音 → 带声；按时间戳标注问题。
5. **达标才扩完整候选**；不达标写原因与差距。

## 6. 两个账号的测试

- `x-superplay-future-intelligence`（未来智能）：优先验证「工程过程能否在同一个画面里讲清楚」。
- `x-superplay-1024`（1024）：优先验证「真实操作与证据对比」。
- 参考（只读）：抖音库 `D:\Projects\Model\douyin-downloader\Downloaded`；1024→「AI趋势报」；未来智能→「小白debug」。
- 画面/声音/标识只作分析，不进成片。

## 7. 决策与最终交付

Round 3 最终交付（用户最终审核）：
1. 基准片 + 抖音参考的带时间戳拆解。
2. 引擎决策表（主链 / 专项留用 / 暂停待补测 / 建议退役）+ 退役模板/效果清单 + 完整可复跑链路。
3. 两个账号的成品（可播放 MP4）+ 对拍样片 + 复跑命令 + 验收回执。
4. 质量结论：哪段达到/超过基准、哪段仍差、为什么、哪些待具名人审。

## 8. 轮次与审计

- **Round 1**（Claude Code · max）：H1–H3、H5 → 基准识别 / 解耦 / 引擎调研 / 对拍初轮 / 两账号样片；写 Round 1 报告与交接。
- **Audit 1**（Codex · 审核）：按最终标准审 Round 1 交付 → 改进清单。
- **Round 2**（Claude Code · max）：吸收 Audit 1 → 补齐对拍与两账号完整候选。
- **Audit 2**（Codex · 审核）。
- **Round 3**（Claude Code · max）：综合两轮审核 → 最佳引擎组合 + 完整制作链路 + 两账号最终成片 → 用户最终审核确认。

## 9. 待用户拍板（grill）

1. 你认可的“定时 Codex 基准片”是哪个文件/SHA？（找不到就按临时对照执行，并在结论里标注）
2. 是否授权在隔离环境安装/验证其他引擎运行时（Remotion / Manim / Motion Canvas / 外部工作区等）？
3. 两账号真实工程题材与素材的授权范围。
4. 是否授权按结论切换生产合成（ADR-023）。
