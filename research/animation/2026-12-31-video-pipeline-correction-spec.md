---
status: spec
canonical: false
issue: "#550"
date: 2026-12-31
---

# 视频生产线路纠正 + 工作台蓝图（2026-12-31）

> 依据：GitHub 开源盘点、各大平台最佳实践调研、仓内线路只读审计（2026-12-31，三路子代理）。方法：Matt Pocock 链（假设 → 拷问 → spec → 纵向切片票 → implement）。本文件是纠正后的线路与票单；实现按票推进。

## 0. 一句话

现在的「线路」不是不够好，是有 P0 断点：官方入口对所有账号项目永久失败（`ONLINE_ASR_BLOCKED`）、M5 合成仍硬编码 Easel 而文档写 HyperFrames+FFmpeg、shot-spec 主链没有生成器、入口有 7 个（可绕门禁的旁路存在）、没有工作台/Agent 驱动层。先修线路，再用开源项目填能力。

## 1. 现状证据（审计摘要）

- 入口 7 个：`make_content`→`produce_video`→`m5_production`→`m5_pipeline` 是官方链；旁路：`m5_production` 直连（无门禁）、`produce_video --diagnostic`、`engine_render --project`、`run_v1 --engine fallback`（写死演示文案）、`video_deliver` 只认 `produce-video.json` STRICT QC_PASSED（官方链走不到）。
- P0-1：`production_gates.runtime_readiness` 对带 `account_slug` 的意图无条件 `ONLINE_ASR_BLOCKED`（`production_gates.py:650-655`），无本地 ASR；`sapi` 被账号项目拒（`production_gates.py:1167-1194`）。
- P0-2：`m5_storyboard_stage.py:346`、`m5_review_stage.py:164` 硬编码 `"engine": "easel"`；preflight 必查 Easel 运行时（`m5_pipeline.py:604`）；visual QC 必查 Huashu（`m5_visual_qc_stage.py:67-95`）。
- P0-3：`motion_planner.build_auto_plan` 只支持 huashu 两后端；无 shot-spec 生成器，普通项目选 hyperframes/pillow-ffmpeg/remotion-film 直接阻断（`m5_motion_stage.py:416-448`）。
- P0-4：`make_content` 旁白无 `existing`（已有录音喂不进）；P0-5：`media_use` 需可信锁（clean checkout BLOCKED）、`material-needs.json` 无生成器、1024 真实录屏 0%、无 BGM 曲库。
- P1：回执 schema 有 7+ 并行；资产清单 4 处同步；`stage_review` 固定 easel 且只写 pending；端到端测试无 `make_content run → QC_PASSED`。
- 工作台：无 ContentOps 视频 Web 工作台（只有 `editorial_workspace.py` 图文回环页、Easel 离线任务页、静态架构图）；`agent_drive.py` 只 4 步。

## 2. 纠正后的线路（阶段 S0–S11 + 6 条控制面）

| 阶段 | 输入 → 输出 | 门禁（硬） | 人审 |
|---|---|---|---|
| S0 Brief 立项 | 账号 DNA、平台、时长、预算、权利边界 → Brief | 必带 `hook_formula`、标题、封面文案；不符合 DNA 不出 | 人确认 Brief |
| S1 Research/证据 | Brief → 来源、claim、权利、可展示素材锚点 | claim↔source↔permission 闭合；生成内容不得当证据 | 文案/证据审核 |
| S2 Proposal 方案 | → 2–3 概念、renderer route（**在此锁引擎**）、成本估算、样片计划 | 预算与 renderer 锁定；疑义默认关（克制） | 人选题/选概念 |
| S3 Script 口播 | → 逐字稿/旁白、beats、claims、时长预算 | 3 秒钩子（禁自报家门）；`字数=目标秒数×220cpm ±10%`；每 15s 信息点；CTA 单一 | copy_review 人审 |
| S4 Storyboard/镜头计划 | → 镜头表、视觉意图、资产需求、字幕/动效计划 | 每 beat 有镜头；静止 ≤2s；变化平均 3–7s（不搞 1–3s 强切）；B-roll 不盖前 3 秒；安全区（底 ≥25%） | 人审分镜 |
| S5 配音/时间轴 | → 旁白、词级时间戳、响度、ASR 回检；支持 `existing` 已有录音 | ASR 回检 detector；静音裁剪默认 >0.6s；数字/缩写读法预处理 | 人抽听 |
| S6 素材 | → 资产清单（来源/许可/权利/校验/生成标记） | 权利清；生成资产 `generated=true` 不当证据；与 timeline 一 asset 一 active | 人选 take |
| S7 时间线/EDL | → 唯一时间线：每 placement 一个 active asset；字幕轨 | 单时间线 lint；字幕 t=0 起；对齐校验；pre-compose validation | — |
| S8 合成/渲染 | 锁定时间线 → Master MP4 + 平台变体 + manifest（hash） | **HyperFrames 0.10.75 shot-spec 渲染 + FFmpeg 合成**；确定性；Pillow 为等价回退/校验 | — |
| S9 QC | → QC 报告（ffprobe/抽帧/亮度/响度/字幕/claim/ASR） | 硬失败阻断，不得带病交付 | — |
| S10 人工验收 | → review receipt（approve/reject + reasons） | 具名人审；不得自动 approve；`production_ready=false` 到人签 | 具名 |
| S11 交付/学习 | 已批 Master → 平台变体/标题/封面/排期；48h 数据（3s 留存/完播/评论词）回流 | 平台规格校验；授权后才发布；AI 内容标识；**独立 compliance 门禁**（6 步自检+平台词库） | 人签发 |

**控制面**：①Evidence/Rights ledger；②Project/Run ledger（阶段状态/checkpoint/决策/成本/回执/hash，覆盖留档不覆盖）；③唯一 Timeline/EDL；④Renderer adapter（HyperFrames 主、FFmpeg 封装、Pillow 等价回退、其它专项 —— 按 proposal 锁定路由，不硬编码）；⑤Cost/Provider 治理；⑥权限（Web 要认证；Agent 是编辑者不是超级用户；命令校验 + operation receipt；发布、浏览器自动化人工确认）。

**反模式（不做）**：引擎先行；无唯一时间线；跳过调研/方案/分镜门禁；无证据/权利绑定；无人工门禁自动发布；无 checkpoint/审计；静默替换 provider/renderer；无 pre-compose validation/post-render QC；先做平台变体后做 master；无视许可证（AGPL/GPL/非 OSI 直接上生产）；无认证 Web 工作台。

## 3. 开源项目填充表（GitHub）

**借鉴蓝图（不复制代码）**：OpenMontage（AGPL；阶段 manifest+checkpoint+审批+渲染后自检 —— 最接近的成熟控制面）、OpenDirector（Apache-2.0；共享 Project Host、命令校验+回执、plan-first、Chat+Canvas+Timeline）、Easel（Apache-2.0；账号画像/五层运营闭环/人工审核发布）、ArcReel（AGPL；资产复用/版本回滚/费用追踪）、Toonflow（MIT；画布连线=资产引用/换资产联动）。

**直接采用 / 能力填充**：
- 渲染：HyperFrames（Fn 主渲）、FFmpeg（编码/封装/混音/抽帧）；Remotion 仅可选专项；Manim 公式专项。
- ASR/词级时间戳：faster-whisper + WhisperX（补 now 缺失的本地 ASR，解掉 `ONLINE_ASR_BLOCKED`）。
- TTS：CosyVoice / F5-TTS / Chatterbox（候选，先实测）；克隆须同意/权利记录。
- 字幕对齐/断点续跑参考：VideoLingo；口型：MuseTalk（后期）。
- 长转短/竖屏重构：AutoClip / OpenShorts（后期可选）。
- 编排（若需要）：LangGraph（MIT，checkpoint/resume/human-in-the-loop）。
- 仅作生成能力后端：ComfyUI（GPL，别当工作台）。
- 明确不用：ShortGPT、story-flicks、AutoGen、Wav2Lip（许可/维护原因）。

## 4. 工作台蓝图（两层 + 一个 Host）

- **共享 Project Host**（本地服务/库）：项目、阶段、证据/权利账本、资产、唯一时间线、QC/审批、成本/回执；**Web UI、CLI、Agent 全走同一组经过校验的命令，每次写返回 operation receipt**（参考 OpenDirector）。
- **运营层**（参考 Easel）：账号画像、选题/内容日历、发布中心、数据归因。
- **生产控制台**（参考 OpenMontage Backlot + ArcReel）：项目看板（阶段/等待审批原因/成本）、证据与资产面板、时间线/预览、QC 报告、人审。
- **Agent 驱动**：coding agent 通过 Host 命令推进（plan-first，改前确认）；不能绕过门禁；**同样可以用我们自己的 Coding agent 来驱动**。
- 权限：Web 只回环/需认证；agent 有权限档位；发布需人确认；默认关闭危险项（克制）。

## 5. 纵向切片票（按顺序）

- **T1 线路解锁**：清掉 `ONLINE_ASR_BLOCKED` 硬阻断（接本地 ASR 检测器或显式策略）；`make_content` 旁白支持 `existing`；收敛到唯一官方入口（`m5_production` 直连/`--diagnostic` 带显式警告或降级为诊断）；端到端 `make_content run` → `QC_PASSED` 可跑通（stub/真跑）。
- **T2 M5 合成对齐主链**：去掉 `m5_storyboard/motion/review` 里硬编码 `easel`；preflight 按选定渲染器（HyperFrames+FFmpeg 主链；Pillow 回退）；visual QC 不再硬要 Huashu。
- **T3 shot-spec 生成器**：`motion_planner` 为 hyperframes/pillow-ffmpeg 生成 `motion.shot_plan`（从 script/storyboard/旁白）；普通项目可直接走主链。
- **T4 统一的 Project/Run ledger + receipt schema 收敛**（合并 7 个并行 schema；检查点/决策日志/覆盖留档）。
- **T5 Workbench Project Host + CLI**（受校验命令 + operation receipt；替代 `agent_drive.py` 4 步）。
- **T6 最小 Web 工作台**（项目看板/阶段/回执/审批；本机；auth）。
- **T7 证据/权利账本草图 + 素材闭环**（`material-needs.json` 生成器、media_use 锁放开到可本地跑、1024 真实录屏路径）。
- **T8 合规门禁 + 安全区修正（DNA margin_v 120px → 按平台口径）+ 标题/封面先行**。
- **T9 数据回流**：48h 指标（3s 留存/完播/评论词）→ 反馈模板。

## 6. 假设清单（待验证/待用户拍板）

| # | 假设 | 验证 |
|---|---|---|
| A1 | 官方入口被 `ONLINE_ASR_BLOCKED` 卡死是要先修的唯一 P0 | T1 后 `make_content run` 能过 gate |
| A2 | HyperFrames+FFmpeg 是为唯一主链（Pillow 只回退） | T2 后 M5 compose 出片 |
| A3 | 工作台以「共享 Project Host + CLI/Web/Agent」为形态（非新造 UI 大系统） | T4/T5 先做 Host，再 T6 UI |
| A4 | 安全区 120px 是旧值——按平台口径升级 | 与 DNA 作者确认（待拍板） |
| A5 | 开源蓝图：OpenMontage（AGPL 只借鉴）＋OpenDirector（Apache，工作台/命令回执）＋Easel（运营层） | 不直接拷贝 AGPL 代码 |

待用户拍板：①是否按本线路作为唯一主链（砍掉旧旁路）②安全区阈值是否上调③TTS/ASR 选型（哪些实测）④Web 工作台的范围/认证方式。
