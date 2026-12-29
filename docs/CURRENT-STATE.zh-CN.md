---
translation_of: docs/CURRENT-STATE.md
language: zh-CN
translation_status: synced
---

# 当前状态

[English](CURRENT-STATE.md) | [简体中文](CURRENT-STATE.zh-CN.md)
> 最后验证：2026-12-29（按 Owner 指令执行远端分支归档后删除，受保护的 `main` 基准 @ `15d951eb` / `15d951eb8292da5e4f6c1f7bed0e5435db4cebd0`，观测于 2026-12-29 +08:00：25 条非 `main` 的 closed/archived 远端分支先以附注标签 `archive/branch-<slug>-<sha8>` 完整保存在 `origin`（25 个标签目标提交经 `git ls-remote` 逐一验证与分支头 SHA 完全一致），随后从 `origin` 删除（0 失败）。当前 `origin` 仅剩 `main` 与 `feat/video-reviewed-platform-chain`（开放草稿 `#423`，按 Owner 决定保留开放）；本收口 PR 开放期间另有其已登记自分支。 同时将 PR #517 分支 `chore/gov-branch-closeout-20261229`（2026-12-29T05:52:15Z 以 `15d951eb` 合入）由滞后 `active` 标为 `merged`。本分支自条目写入前注册表为 179 条（写入后 180 条：1 persistent、2 active、131 merged、16 archived、30 closed；`closed` 与 `archived` 状态按设计作为历史台账保留，在 `note` 中记录归档标签与远端引用删除事实）。 当前开放：基准上 1 个草稿 PR（`#423`），另有本收口 PR（`#518`）；19 个 Issue（19 个 `ready-for-human`）；`origin` 上 0 个未登记远端分支。仅离线检查；真实账号平台交付、真实渲染、真实 Provider 外发与具名人工验收仍为 `NOT_RUN`。）
> 最后验证：2026-12-29（#511–#516 分支台账对账，受保护的 `main` 基准 @ `115092f4` / `115092f4d2439ace111f162587896d098f8408cd`，观测于 2026-12-29 +08:00：`#511`（`feat/423-b1-asr-local`，`a7b4f0db`，2026-12-29T03:16:01Z 合入）此前已标记 `merged`；`#512`（`feat/423-b2-recording-derivative`，`ade286c2`，2026-12-29T03:52:04Z 合入）、`#513`（`fix/311-m5-motion-omitted-tests`，`0f6167d9`，2026-12-29T03:57:15Z 合入）、`#514`（`feat/423-b4-hyperframes-import`，`df2b2fac`，2026-12-29T04:26:03Z 合入）、`#515`（`fix/wire-remaining-omitted-tests`，`e8efae1d`，2026-12-29T04:58:10Z 合入）、`#516`（`feat/423-b3-stock-selection`，`115092f4`，2026-12-29T05:13:52Z 合入）由 `active` 更正为 `merged`（五条远端分支均已不在 `origin`）。计入本分支自条目后注册表共 179 条（1 persistent、2 active [草稿 `#423` 的 `feat/video-reviewed-platform-chain` 与 `#517` 的 `chore/gov-branch-closeout-20261229`]、130 merged、16 archived、30 closed）。两条 `archived` 条目（`docs/199-project-state-closeout`、`feat/208-shared-graphic-workflow`）在 `origin` 上已无同名分支引用，其归档提交仍可从 `origin/refactor/p0-dna-multi-engine` 与本地分支到达。已关闭 PR 的分支（`#424`、`#481–#490`、`#502` 等）按既定策略保留其 `origin` 远端引用。当前开放：基准上 1 个草稿 PR（`#423`），另有本收口 PR（`#518`）（`#517`）；19 个 Issue（全部 `ready-for-human`）；`origin` 上 0 个未登记远端分支。仅离线检查；真实账号平台交付、真实渲染、真实 Provider 外发与具名人工验收仍为 `NOT_RUN`。）
> 最后验证：2026-12-29（PR #507–#509 收口于受保护的 `main` @ `4ce78736` / `4ce7873674b18e232bbe495fb86abcf1155524c8`，观测于 2026-12-29 +08:00：#507（`chore/gov-closeout-506`，`e2eba40b`，2026-12-28T18:56:50Z 合入）将 #506 标记为已合并并退役 #383；#508（`fix/254-ac4-design-router-fail-closed`，`27ba33b6`，2026-12-28T19:37:04Z 合入）经 `handoff.check` 交付 Issue #254 AC4 失败关闭批准，Issue #254 已关闭；#509（`docs/255-boundary-closeout`，`4ce78736`，2026-12-28T19:50:15Z 合入）记录了 Issue #255 边界决策（AC3 v1 并集、AC5 仅追加归档、`.pdf` 先发现后拒绝哨兵），Issue #255 已关闭。注册表现有 171 条（1 persistent、1 active、123 merged、16 archived、30 closed）。当前开放：1 个草稿 PR（`#423`），19 个 Issue（全部 `ready-for-human`）；`origin` 上 0 个未登记远端分支。仅离线检查；真实账号平台交付、真实渲染、真实 Provider 外发与具名人工验收仍为 `NOT_RUN`。）
> 最后验证：2026-12-29（PR #506 与 #383 注册表收口，受保护的 `main` @ `a00db0cc` / `a00db0ccc0be98a89729bbe0522dc38ccda30a07`，观测于 2026-12-29 +08:00：PR `#506`（`chore/gov-closeout-500-505`）于 2026-12-28T18:15:31Z 以 `a00db0cc` 合入，远端分支已从 `origin` 消失；已合并且远端缺失的条目 `#383`（`docs/contentops-rollout-governance`，`d5aff126`，2026-12-21T07:39:36Z 合入）依 AGENTS.md §10 从 `config/governance/branch-registry.json` 退役（`2027-01-05` 时 0 个待退役）。注册表现有 168 条（1 persistent、1 active、120 merged、16 archived、30 closed）。当前开放：1 个草稿 PR（`#423`），21 个 Issue；`origin` 上 0 个未登记远端分支。真实平台交付、真实渲染、真实 Provider 外发与具名人工验收仍为 `NOT_RUN`。）
> 最后验证：2026-12-29（PR #500–#505 收口于受保护的 `main` @ `5b6624f0` / `5b6624f0a87a70c2c0ee5c7c49dda1e0f13ea9dc`，观测于 2026-12-29 +08:00：#504（`bcb25b55`）合入 `docs/sync-2026-12-29`；#500（`618ba6d3`）合入 `test/254-ac2-isolate-tamper-cases`（仅测试的 #254 回归隔离）；#501（`ee2423da`）合入 `fix/462-manim-timing-fidelity`（仅离线测试，真实 Manim/LaTeX 渲染 `NOT_RUN`）；#503（`76bc3d6b`）合入 `refactor/254-ac3-single-transition-helper`（#254 AC3 单一 ContentRouter 状态转换辅助）；#505（`5b6624f0`）合入 `feat/255-ac2-hint-wiring`（#255 AC2 显式节拍素材提示，无扫描回退）。#502 于 2026-12-28T17:02:31Z 因被 #504（`bcb25b55`）替代而关闭，远端引用保留在 `origin`。当前开放：1 个草稿 PR（`#423`），21 个 Issue（`#254`/`#255` 仍为 Owner 决策保持开放；19 个 `ready-for-human`）；`origin` 上 0 个未登记远端分支。仅离线检查；真实账号平台交付、真实配音/数字人/Manim 渲染、真实 Provider 外发与具名人工审核仍为 `NOT_RUN`。）
> 最后验证：2026-12-29（PR #496–#499 合入受保护的 `main` @ `f5915c00` / `f5915c00c7394d24f3a809b5e729babb23d5b944`：#499（`c6af4ddd`）对账分支登记；#497（`92adc7d0`）在 `tests/test_m5_evidence.py` 新增 #255 AC1/AC2/AC5 证据回归；#496（`ba9c613d`）新增 5 个 Manim 场景（`formula_derivation`、`formula_focus`、`cycle_graph`、`algorithm_diagram`、`math_graph`）、`sub_beats` 规划/校验与仅能力探测的 TinyTeX 探针，真实 Manim/LaTeX 渲染为 `NOT_RUN`（Issue #462 已关闭）；#498（`f5915c00`）以 `contentops.motion-backend/v1` 作为 M5 动效后端唯一权威，绑定到 `receipts/m5-preflight.json` 并由 `m5_motion_stage` 消费。仅离线检查；真实账号平台交付、真实配音/数字人/Manim 渲染、真实 Provider 外发与具名人工审核仍为 `NOT_RUN`。）
> 最后验证：2026-12-28（PR #492 实时 GitHub 对账，受保护的 `main` @ `c124264b` / `c124264b9903a01e1bdb614d89bd22f545378ae5`，观测于 2026-12-28T20:52:00+08:00 / 2026-12-28T12:52:00Z：22 个开放 Issue [3 个 `ready-for-agent`、19 个 `ready-for-human`]，2 个开放 PR [`#423` Draft 因独有 `stock_selection.py`/`recording_derivative.py` 保留，`#492` Open 本身]，`origin` 共 27 个远端分支）。本轮已合入 `main`：`#493`（`bb49d03b`）、`#473`（`595a075f`）、`#480`（`b2d3eb9c`）、`#478`（`475444ec`）、`#494`（`a0a9cc6f`）、`#491`（`c68d6d9c`）、`#495`（`c9802dc6`）、`#475`（`27ac417b`）、`#474`（`1d4bab3f`）、`#477`（`c124264b`）。因被替代而关闭（保留远端引用）：`#424`（经 `#494` 窄回收）与 `#481`–`#490`（汇入 `#491`）。`config/governance/branch-registry.json` 现有 158 条（1 persistent、2 active、110 merged、16 archived、29 closed；0 漏登、0 孤儿 active）。Draft ADR-023 合并后已重开 `#464`，保留 `ready-for-human` 合成器选型决策。仅离线检查；真实账号平台交付、真实配音/数字人渲染、真实外部请求与具名人工审核仍为 `NOT_RUN`。
> 最后验证：2026-12-28（Issue #461 / #140-T5：提取 `contentops.workflow.m5_pipeline`，`scripts/m5_production.py` 1147→635 行；基线 `main` @ `a0a9cc6f`；仅离线测试，实跑验收仍为 `NOT_RUN`。）
> 最后验证：2026-12-27（PR #455 治理快照，受保护的 `main` @ `f9382b43`，观测时间 2026-12-27T04:23:29+08:00 / 2026-12-26T20:23:29Z：29 个开放 Issue，7 个开放 PR）。PR `#466` 于 2026-12-26T20:21:31Z 以合并提交 `f9382b438decb2e57994b32f80c6c39807ca6f7c` 合并（PR head `5adb070e`；源分支 `chore/docs-gitignore-index-pytest` 已从 origin 消失）；PR `#467` 于 2026-12-26T20:11:12Z 以合并提交 `c2f2598d71c1dceb741df35ae94776622b9d3d19` 合并（PR head `3bed7fbb`；源分支 `fix/453-video-cached-platform-scope` 已从 origin 消失）。同一快照观测到的开放 PR：`#423` 草稿、`#424` 草稿、`#455` 开放、`#456` 草稿（写入边界审计暂缓，head `8d07d19b` 未变）、`#465` 草稿（登记保留在其自身草稿 PR，head `4b6fcfba`）、`#468` 草稿 @ `da037a9e`（验收暂缓：权利边界与章节转场范围；本次不开发）、`#469` 草稿 @ `9d9c7ca9`。实时 GitHub 仅只读观测 PR 状态/head ref 与开放数量；不声称任何实时检查或测试通过；仓库检查仅离线完成；真实账号平台交付、真实音频/配音/数字人生成、真实 Provider 外发与具名人工审核仍为 `NOT_RUN`。
> 最后验证：2026-12-27（Wave 3 治理收口基线，受保护的 `main` @ `0bbe073d`）。汇总已合并的七个 Wave 3 PR `#377`/`#441`/`#442`/`#443`/`#444`/`#445`/`#438`，`#421` 在 `#440` 与 `#443` 落地后于 2026-12-27 关闭为已替代（延期条款留在草稿 `#424`），以及已关闭 Issue `#256`/`#258`。仅完成离线仓库验证；真实账号平台交付、真实音频/配音/数字人生成、真实 Provider 外发与具名人工审核仍为 `NOT_RUN`。
> 最后验证：2026-12-27（PR #438 与受保护的 `main` @ `118ab6a2` 同步；Refs #294/#437/#438）。保留 #441 显式 ASR 出口/成本授权与 UNKNOWN 对账、#442 合成项目锁与崩溃恢复、#443 图文视觉证据复切、#444 Easel 运行时安全与 M5 预检、#445 诚实测试汇报、#438 从旁白零偏移起算的运营者 BGM 曲库有效窗口 ≥18 dB 实测，以及 #377 原生尾段混音与 #438 主输入循环修复；仅离线测试，未做真实服务出口、配音/数字人渲染、人工试听或发布验收。
> 最后验证：2026-12-27（Issue #258 AC1–AC4，`fix/258-ci-skill-baseline`，基于 `main` @ `fa527ff5`）。仓库基线优先解析工作树本地的 `.agents/skills`，再解析宿主全局 `~/.agents/skills`，且绝不写入全局库；`runtime/content-skill-status.json` 记录 `verified_on: 2026-12-27` / `verified_branch: main`。各可跳过的独立测试套件改用 `scripts/test_harness.py`：PASS 与 SKIP 分开计数并给出实际执行数，有跳过或零执行时不再打印 `All N passed`，零声明套件直接失败。`scripts/dev_check.py` 将可复现的仓库检查与宿主相关/环境阻塞检查分开分类，绝不把 SKIP 当作 PASS。仅完成离线仓库验证；`#433` Git 失败即关闭行为保持不变；跨仓库的宿主全局 Skill 同步为 `NOT_RUN`。
> 最后验证：2026-12-27（PR #443 主线同步：`main` @ `d631ab4e` 已含 #441 ASR 外发/成本授权与 #442 合成锁/恢复，并保留 #424 图文视觉证据复切）。仅离线验证，真实平台交付仍为 `NOT_RUN`。
> 最后验证：2026-12-27（Issue #256 AC2–AC4 运行时安全，基于 `main` @ `84d788a5`）。引擎切换保持 active/role 一致，宿主解析活动引擎树并在锁不一致或别名/重叠路径时阻断，解析器拒绝别名/逃逸/重叠路径，media-use 受信锁将 `verb_prefix` 绑定到已批准基线，M5 预检在必需视觉 QC/Easel 运行时缺失时于高成本阶段前失败关闭。仅合成夹具与模拟验证；pin 仍为 v0.3.0 @ `bb3c8ff`。
> 最后验证：2026-12-26（#424 复切，基于 `main` @ `176973ae`；Refs #253 #255 #295，承接 #421 剩余图文条款）。声明 `visual_evidence_required` 的当前图文 brief 执行逐图 role/origin/ALT/AIGC/权利/位置契约，把图片与权利文档字节绑定进文案审核和回执（`visual_binding`），交付前须有已绑定回执（未绑定的本地回执进入 `RECONCILE_DELIVERY`，不会升级）。Studio 预览检查兼容 Windows 换行；真实平台交付仍为 `NOT_RUN`。
> 最后验证：2026-12-27（fix/319-compose-lock-and-recovery，基于受保护的 `main` @ `d631ab4e`；Issue #319，从 PR #423 提取）。为合成、M5 与打包写入加入项目级视频事务锁与崩溃恢复：中断的尝试恢复先前规范的视频 SHA-256 与回执；声明的人像/后处理失败会阻止进入审核；成功替换会使绑定旧字节的 QC 与人工审核失效。仅离线测试；未做真实配音、数字人或平台实跑验收。

> 最后验证：2026-12-27（PR #438 `feat/437-bgm-library`，已与 `main` @ `118ab6a2` 对齐；Refs #294/#437/#438）。固定 v0.3 适配器在已渲染的原生底轨上混入声明的旁白、音乐与音效，不补静音到可听原生音轨（闪避前精确验证解码后的原生覆盖，闪避通道对主输入循环并由画面样本数限长，避免 ffmpeg 8.0.1 sidechaincompress 在主输入 EOF 时丢弃尾部帧，至多容忍一帧取整且不补静音）；原生底轨偏短或混音失败时保留已审终版，且运营者 BGM 曲库按有效窗口实测的 `bgm_volume`（从旁白零偏移起算，至少比旁白低 18 dB）原样驱动该本地混音。仅本地候选；未升级引擎，未完成发布或试听验收。

> 最后验证：2026-12-27（草稿 PR #377 复切，基于 `main` @ `e381b5d0`；Refs #294）。固定 v0.3 适配器在已渲染的原生底轨上混入声明的旁白、音乐与音效，不补静音到可听原生音轨；原生底轨偏短或混音失败时保留已审终版。仅本地候选；未升级引擎，未完成发布或试听验收。
> 最后验证：2026-12-26（草稿 #370 `fix/visual-material-advice` 候选，基于 `main` @ `2f5d5987`）。为 `make_content.py check --visual-advice` 新增按需只读的本地分镜素材建议；不渲染、不授权、不写文件，且该草稿尚未合并。
> 最后验证：2026-12-26（草稿 PR #376，Refs #294，基于 `main` @ `2f5d5987`）。明确声明循环 BGM 时，适配器在复制或烧录字幕前核对音轨覆盖画面时序；保留零 `bgm_volume`、已有终版及全部审核/发布门禁。仅本地候选；未升级引擎，未完成发布或试听验收。
> 最后验证：2026-12-26（fix/306-qc-artifact-binding-governed，基于受保护的 `main` @ `2f5d5987`；Issue #306）。技术 QC 回执绑定实测视频 SHA-256：字节未变才保持有效，同路径替换或旧版仅路径回执视为过期，可变输入或 QC 进程失败不能把旧 PASS 升级，重新对当前字节执行 QC 可恢复有效性。人工审核与发布门禁保持关闭；assembler 原子化留在独立任务（#319）。
> 最后验证：2026-12-26（#364 作者 SRT 重叠保护，基于 `main` @ `01d89150` 合并）。直接组装在解析或调用渲染器前拒绝重叠或乱序的作者 SRT 字幕以及 ASS 厘秒精度下时长为零的字幕；相接时间合法，#431 原子提交保持不变。这是本地候选结果，不是正式成片或实跑验收。
> 最后验证：2026-12-26（`fix/video-current-evidence-source-bytes`，PR #365，基于 `main` @ `ce963883`）。视频预检 `evidence_links` 门禁新增 `_video_source_bytes`：按证据包记录的摘要复核本地授权 ClaimLedger 来源的当前字节，在生产前报告 `EVIDENCE_SOURCE_STALE`、`EVIDENCE_SOURCE_INVALID` 或 `EVIDENCE_SOURCE_MISSING`，不改写稿件审核记录。这是离线文件一致性检查，不等于事实相关性、稿审或发布通过。
> 最后验证：2026-12-26（`fix/300-reviewed-video-selection`，PR #334，Refs #300，已合入 `main` @ `01d89150`）。`video_deliver.py` 只打包并交接严格生产记录指定的成片，且要求当前 PASS 的 QC 绑定同一实测 SHA-256；缺片、同路径替换或旧包均拒绝，模糊补边横版只供诊断，交接前须有绑定精确 `video_target` / `video_sha256` 的具名人审决定。不授予发布权限。
> 最后验证：2026-12-26（`feat/graphic-account-isolation-image-strategy`，基于 `main` @ `bf1a62f2`）。新增图文交付的按账号浏览器 profile 隔离与登录身份校验；基于 skill 模板与内置参考原文的 `codex → minimax → html` 生图路由及 `knowledge-comic` 技能卡；预览/尝试回执与已验证回执分开写入（`write_delivery_receipt`）；`platform_delivery.py status` 与自检改按 `workflow_routes` 核对七平台路由。平台实跑验收仍为 `NOT_RUN`。
> 最后验证：2026-12-26（PR #368 `fix/remotion-preflight-browser-readiness`）。Remotion 预检仅当所选的本地浏览器在探测超时内返回可识别的浏览器版本时才视为可用；只核验本地浏览器可用性，不代表已渲染或已授权。
> 最后验证：2026-12-26（#320 离线 ASR 边界，基于 `main` @ `2f5d5987`）。恢复 #332 的受限离线旁白回检边界：默认不启动线上服务或 MiniMax CLI；缺少检测证据记为 `SKIPPED` 并要求人工复听，账号绑定自动审核在无证据时于渲染前停止。未发生真实外发、凭据、扣费或发布。
> 最后验证：2026-12-26（#320 显式在线 ASR 外发/成本授权，基于 `main` @ `176973ae`）。新增可离线验证的按需开启契约：任何在线调用前必须有绑定 `(audio_sha256, processor, purpose, expires_at, cost_scope)` 的授权；缺失/过期/无时区/不匹配/超限的授权在零凭据读取、零传输调用前拒绝；音频字节只读取一次并上传已核验字节；持久化的 `receipts/asr-usage.json` 用量阻止授权重放（`DELIVERED` 对账保留计数，`NOT_DELIVERED` 释放预留）；任何 UNKNOWN 传输结果（含非 OSError 的适配器异常）记录须对账回执，并在具名人员对账前阻断盲目重试或验收。默认离线/人工路径及 `production_ready: false` / `publish_authorized: false` 保持不变；真实服务外发、凭据、扣费与人工复听仍为 `NOT_RUN`。
> 最后验证：2026-12-26（#294 草稿 #375，基于 `main` @ `224c2066`）。正式视频 QC 与素材验证拒绝画轨未覆盖媒体时间线，正式 QC 在旧版控制台以 UTF-8 写出 JSON；此项为本地候选，不代表生产或平台已验收。
> 最后验证：2026-12-24（`feat/x-articles-wechatsync-draft`，PR #420，基于 `main` @ `63b46a20`）。新增 X Articles `wechatsync:x` 仅草稿同步、日计划首发/节奏字段（`graphic_daily.py`）、平台合规与时效台账（`graphic-platforms.yaml`）、离线通道预检（`platform_delivery.py health`），以及统一 `image_router`、`browser_runtime`、`creator_grill` 门禁、`batch_deliver.py --manifest` 与 `draft_attempts.py supersede`；掘金默认使用独立 profile（`.runtime/juejin-browser`），WeChatSync 启动前校验扩展 `>= 2.0.11`。实盘验收、掘金登录与 token 轮换仍为外部操作项。
> 最后验证：2026-12-22，生产代码基线为 `main` @ `dc1620d5`。仓库验证与平台实跑验收分别记录。
> 最后验证：2026-12-26（#374 Easel 字幕字号覆盖，基于 `main` @ `224c2066`）。`scripts/assemble_easel.py` 为 SRT/镜头字幕基础字号新增可选 `--sub-size`，保留默认值与作者 ASS 样式，并在渲染前拒绝非法或冲突取值。仅本地测试，不代表平台或真人验收。
> 最后验证：2026-12-26（PR #438，Refs #437，已与 `main` @ `176973ae` 对齐）。新增运营者 BGM 曲库（`config/media/bgm-library.json`，登记 The king / Winning game / Among the stars / Lifetime / Coming days）：音频与 `contentops.media-rights-review/v1` 权利记录留在本机 `assert/bgm/` 或 `CONTENTOPS_BGM_LIBRARY`；`make_content.py answer --bgm library [--bgm-track <id>]` 记录并可在重新回答时刷新策略（手动/关闭会禁用该块，交互默认仍是 `none`）；M5 复制一首权利记录以 `audio_sha256` 绑定当前音频的已清权曲目，用 `measure_audio` 在组装后的旁白节目窗口内实测旁白与导入曲目（曲目较短时循环、到窗口末尾截断，与钉死的 Easel BGM 放置方式一致），按 `bgm_planner` 增益计算为 `>=18 dB` 目标推导线性 `bgm_volume`，再把 `bgm` 与实测 `bgm_volume` 交给分镜。缺文件、未绑定权利、静音、无效测量或无法确定节目窗口都会失败关闭；本地音频与权利 sidecar 覆盖所有支持后缀并保持忽略；不下载、不联网、不调用 Provider、不批准发布，也不宣称最终混音或试听验收，以及旁白窗口之外的任何路径（原生对白、后处理 H3 片头片尾）。在固定 v0.3 原生尾段路径上，该实测线性 `bgm_volume` 由本地混音原样应用，可听原生音轨不补静音，原生底轨偏短仍失败关闭。

> 最后验证：2026-12-26（#311 离线候选）。受保护的 `main` @ `bf1a62f2`；#311 是隔离离线候选，不是引擎实测。
> 最后验证：2026-12-20，`main` @ `1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e`（仅文档的 #356；[CI 50511190476](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50511190476) 三项通过）。#292 候选新增离线取材建议，未合入、未上平台。
> 最后验证：2026-12-19——`main` @ `f633d16bc5d03b873ec28db7f047eeffa1033ac9`; 视频合成在目标同目录暂存，通过完整解码后原子替换；工作台及正式生产不沿用旧片或换片后的质检结果。本次未做原生账号验收。

## 已有能力

| 环节 | 已核对的仓库能力 | 执行入口与依据 |
| --- | --- | --- |
| 预研与共用生产 | 已有账号路由、预研签批、事实与证据关联、文案审核及 Bundle 交接。`make_content.py` 是稳定生产入口。 | [生命周期](CONTENT-LIFECYCLE-STAGES.md) · [预研](PRECOPY-RESEARCH.zh-CN.md) · [运行手册](RUNBOOK.zh-CN.md) |
| 图文 | 七个平台与两个账号可规划为 14 个目标。共用交付简报、原生打包、适用的草稿检查及账号锁已实现，离线校验已通过。 | [平台交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) · [平台状态](PLATFORM-INTEGRATION-STATUS.zh-CN.md) |
| X 编辑轨道 | 短帖人工发布（`MANUAL_ONLY`），X Articles 支持经 `wechatsync:x` 仅建草稿不发布；按账号隔离交付包、稿件建议和本地指标复盘。已确认的账号身份与兼容规则由交付 Spec 维护。 | [X 交付与身份](SPEC-PLATFORM-DELIVERY-AUTOMATION.md#24-x-身份隔离) · [X 本地运营](X-LOCAL-LEARNING-LOOP.md) |
| 视频 | 固定版本 Easel、视频制作与质检、平台交付包和人工审片环节可用，双账号真实交付仍待验收。 | [质量标准](QUALITY-STANDARD.zh-CN.md) · [视频实跑验收](REAL-DELIVERY-ACCEPTANCE.md) |
| 运营 | 每日简报汇总选题、排期、图文矩阵与账号语感样本，已有本地指标回收、实验复盘和读者反馈入箱。 | [编辑运营](EDITORIAL-OPS.md) · [指标回收](METRICS-REVIEW.md) |

Easel 固定为 `v0.3.0`（`bb3c8ff0463f`），TrendRadar 固定为 `v6.11.0`（`ceabb027`）。实际可用性由本机已安装的运行时和授权配置决定。 [Easel 锁文件](../runtime/easel.lock.json) · [TrendRadar 锁文件](../runtime/trendradar.lock.json)

`resolve_easel.py --bootstrap` 只以当前引擎声明的 pin 根目录为目标；若该目录与另一已声明引擎根目录（例如 `.runtime/easel` 的 v0.2.1 回滚树）重叠，或经过符号链接/junction 别名，则在任何改动之前失败关闭。`bootstrap.ps1` / `bootstrap.sh` 完成既有工具链与锁文件检查后转交给同一受保护解析器，并透传其退出码。该行为仅由合成夹具、静态检查与仅解析的原生语法检查验证，不代表真实运行时结果；本次未对实机运行时执行重新引导。

## 实跑验收

- **图文。** 微信公众号、知乎、CSDN、X、掘金、头条号、微博共同验收原生交接、人工发布和 URL、指标观测、反馈复盘和资产归档。核对基线的实跑验收仍为 `NOT_RUN`。各平台、账号和动作的具体任务见[交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md)和 [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues)。
- **视频。** 对交付的确切成片检查字幕、音轨与素材权利，分别记录人工审片与真实交付。双账号样本由 [#199](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/199) 跟踪。
- **复盘与资产。** 后续选题使用已验证的发布与指标、经允许记录的读者反馈。知识库投影和衍生分析处于提案阶段。 [反馈闭环 #224](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/224) · [知识库与分析 Spec](SPEC-KNOWLEDGE-AND-ANALYTICS.md)

## 核验入口

| 要查什么 | 去哪里核验 |
| --- | --- |
| 当前开放任务与合并状态 | [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) · [Pull requests](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls) |
| 平台支持的动作和账号范围 | [平台状态](PLATFORM-INTEGRATION-STATUS.zh-CN.md) · [图文配置](../config/platforms/graphic-platforms.yaml) · [视频配置](../config/platforms/video-platforms.yaml) |
| 运行及规则变化的证据 | 查实际动作与产物对应的回执、现行 Spec 或 ADR 及验收 Issue。核验范围见[测试计划](TEST-PLAN.zh-CN.md)。 |
| 历次状态与核验细节 | [2026-12-22 中文冻结快照](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.zh-CN.md) · [英文冻结快照](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.md) · [文档索引](INDEX.zh-CN.md) |

### Git — 2026-12-29（远端分支归档与删除收口）

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照）。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `15d951eb`（完整 `15d951eb8292da5e4f6c1f7bed0e5435db4cebd0`，受保护；本收口 PR 之前的基准） |
| 远端分支清理 | 25 条非 `main` 的 `closed`/`archived` 远端分支先归档为 `origin` 上的附注标签 `archive/branch-<slug>-<sha8>`（25/25 提交 SHA 核验一致），随后从 `origin` 删除（`删除 25 条、0 失败`）；标签与提交映射写入 `config/governance/branch-registry.json` 各条目 `note` |
| 现存非 `main` 远端分支 | 基准上 1 条（开放草稿 `#423` 的 `feat/video-reviewed-platform-chain`，按 Owner 决定保留开放）；加上本收口 PR 分支（`chore/remote-branch-archive-closeout-20261229`，已登记自条目） |
| 开放 PR | 基准上 1 个草稿 PR（`#423`），另有本收口 PR（`#518`） |
| 开放 Issue | 19（19 个 `ready-for-human`） |
| 远端分支 | 基准上 2 条（`main` + `#423` 分支），本收口 PR 开放期间 3 条；全部已登记（0 漏登） |
| 注册表条目 | 自条目前 179 条（已合并 PR #517 的 `chore/gov-branch-closeout-20261229` 由滞后 `active` 改为 `merged`，合并提交 `15d951eb`），含自条目 180 条（1 persistent、2 active、131 merged、16 archived、30 closed） |
| 未执行 | 仅离线检查；真实账号平台交付、真实渲染、真实 Provider 外发与具名人工验收仍为 `NOT_RUN` |

### Git — 2026-12-29（PR #511–#516 注册表收口）

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照）。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `115092f4`（完整 `115092f4d2439ace111f162587896d098f8408cd`，受保护；本收口 PR 之前的基准） |
| 已合并 PR | `#511`（`feat/423-b1-asr-local`，`a7b4f0db`，2026-12-29T03:16:01Z 合并；此前已是 `merged`）、`#512`（`feat/423-b2-recording-derivative`，`ade286c2`，2026-12-29T03:52:04Z 合并）、`#513`（`fix/311-m5-motion-omitted-tests`，`0f6167d9`，2026-12-29T03:57:15Z 合并）、`#514`（`feat/423-b4-hyperframes-import`，`df2b2fac`，2026-12-29T04:26:03Z 合并）、`#515`（`fix/wire-remaining-omitted-tests`，`e8efae1d`，2026-12-29T04:58:10Z 合并）、`#516`（`feat/423-b3-stock-selection`，`115092f4`，2026-12-29T05:13:52Z 合并；`#512`–`#516` 由滞后 `active` 更正为 `merged`） |
| 开放 PR | 基准上 1 个草稿 PR（`#423`），另有本收口 PR（`#518`）（`#517`） |
| 开放 Issue | 19（全部 `ready-for-human`） |
| 远端分支 | `origin` 上原有 26 个非 `main` 远端分支，连同本 PR 分支共 27 个（全部已登记，0 个漏登）；2 条 `active` 注册表条目（`#423`、`#517`） |
| Archived 条目说明 | `docs/199-project-state-closeout` 与 `feat/208-shared-graphic-workflow` 在 `origin` 上已无同名分支引用；归档提交 `43b71119` 与 `3b2fec9a` 仍可从 `origin/refactor/p0-dna-multi-engine` 与本地分支到达。已关闭 PR 引用（`#424`、`#481`–`#490`、`#502`）按既定策略保留在 `origin` |
| 注册表条目 | 179（含本分支自条目；1 persistent、2 active、130 merged、16 archived、30 closed） |
| 未执行 | 仅离线检查；真实账号平台交付、真实渲染、真实 Provider 外发与具名人工验收仍为 `NOT_RUN` |

### Git — 2026-12-29（PR #507–#509 收口）

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照）。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `4ce78736`（完整 `4ce7873674b18e232bbe495fb86abcf1155524c8`，受保护） |
| 已合并 PR | `#507`（`chore/gov-closeout-506`，`e2eba40b`，2026-12-28T18:56:50Z 合并；将 `#506` 标记为已合并并退役 `#383`）、`#508`（`fix/254-ac4-design-router-fail-closed`，`27ba33b6`，2026-12-28T19:37:04Z 合并；经 `handoff.check` 交付 Issue `#254` AC4 失败关闭批准，Issue `#254` 已关闭）、`#509`（`docs/255-boundary-closeout`，`4ce78736`，2026-12-28T19:50:15Z 合并；记录 Issue `#255` 边界决策：AC3 v1 并集、AC5 仅追加归档、`.pdf` 先发现后拒绝哨兵，Issue `#255` 已关闭） |
| 开放 PR | 1 个草稿 PR（`#423`） |
| 开放 Issue | 19（全部 `ready-for-human`） |
| 远端分支 | `origin` 上 0 个未登记远端分支 |
| 注册表条目 | 171（1 persistent、1 active、123 merged、16 archived、30 closed） |
| 未执行 | 仅离线检查；真实账号平台交付、真实渲染、真实 Provider 外发与具名人工验收仍为 `NOT_RUN` |

### Git — 2026-12-29（PR #506 与 #383 注册表收口）

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照）。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `a00db0cc`（完整 `a00db0ccc0be98a89729bbe0522dc38ccda30a07`，受保护） |
| 已合并 PR | `#506`（`chore/gov-closeout-500-505`，2026-12-28T18:15:31Z 以 `a00db0cc` 合并；远端分支已从 `origin` 消失） |
| 退役注册表条目 | `#383`（`docs/contentops-rollout-governance`，`d5aff126`，2026-12-21T07:39:36Z 合并）依 AGENTS.md §10 从 `config/governance/branch-registry.json` 移除；`2027-01-05` 时 0 个待退役 |
| 开放 PR | 1 个草稿 PR（`#423`） |
| 开放 Issue | 21 |
| 远端分支 | `origin` 上 0 个未登记远端分支 |
| 注册表条目 | 168（1 persistent、1 active、120 merged、16 archived、30 closed） |
| 未执行 | 仅离线检查；真实平台交付、真实渲染、真实 Provider 外发与具名人工验收仍为 `NOT_RUN` |

### Git — 2026-12-29（PR #500–#505 收口对账）

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照）。

| 项目 | 实时核验值 |
| --- | --- |
| 默认分支 | `main` @ `5b6624f0`（完整 `5b6624f0a87a70c2c0ee5c7c49dda1e0f13ea9dc`，受保护） |
| 已合并 PR | `#504`（`bcb25b55`，`docs/sync-2026-12-29`，2026-12-28T16:47:53Z 合并）、`#500`（`618ba6d3`，`test/254-ac2-isolate-tamper-cases`，2026-12-28T17:12:27Z 合并）、`#501`（`ee2423da`，`fix/462-manim-timing-fidelity`，2026-12-28T17:28:11Z 合并）、`#503`（`76bc3d6b`，`refactor/254-ac3-single-transition-helper`，2026-12-28T17:41:09Z 合并）、`#505`（`5b6624f0`，`feat/255-ac2-hint-wiring`，2026-12-28T17:56:41Z 合并） |
| 关闭替代 | `#502`（`chore/gov-closeout-481-490-496-499`）于 2026-12-28T17:02:31Z 因被 PR `#504`（`bcb25b55`）替代而关闭；远端引用保留在 `origin` |
| 开放 PR | 1 个草稿 PR（`#423`，`feat/video-reviewed-platform-chain`） |
| 开放 Issue | 21（`#254` 与 `#255` 仍为 Owner 决策保持开放；19 个 `ready-for-human`） |
| 远端分支 | `origin` 上 0 个未登记远端分支 |
| 注册表条目 | 168（1 persistent、1 active、120 merged、16 archived、30 closed） |
| 未执行 | 仅离线检查；真实账号平台交付、真实配音/数字人/Manim 渲染、真实 Provider 外发与具名人工审核仍为 `NOT_RUN` |

### Git — 2026-12-29（PR #496–#499 收口对账）

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照）。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `f5915c00`（完整 `f5915c00c7394d24f3a809b5e729babb23d5b944`，受保护） |
| 已合并 PR | `#499`（`c6af4ddd`，分支登记对账）、`#497`（`92adc7d0`，Issue #255 AC1/AC2/AC5 证据回归）、`#496`（`ba9c613d`，Issue #462 已关闭；5 个 Manim 场景、`sub_beats`、TinyTeX 探针；真实渲染 `NOT_RUN`）、`#498`（`f5915c00`，Issue #254 AC2 统一动效后端权威） |
| 注册表条目 | 163（1 persistent、2 active、115 merged、16 archived、29 closed），来自四个已合并分支更新与 `docs/sync-2026-12-29` 自身登记 |
| 未执行 | 仅离线检查；真实账号平台交付、真实配音/数字人/Manim 渲染、真实 Provider 外发与具名人工审核仍为 `NOT_RUN` |

### Git — 2026-12-28（PR #492 实时对账）

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照）。

| 项目 | 实时核验值 |
| --- | --- |
| 默认分支 | `main` @ `c124264b`（受保护） |
| 开放 PR | 2（`#423` Draft 保留，`#492` Open 本身） |
| 开放 Issue | 22（3 个 `ready-for-agent`：`#254`/`#255`/`#462`；19 个 `ready-for-human`，含重开的 `#464`） |
| 远端分支 | `origin` 共 27 个（0 漏登） |
| 注册表条目 | 158（1 persistent、2 active、110 merged、16 archived、29 closed） |

### Git — 2026-12-28（Issue #461 / #140-T5 M5 流水线提取）

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照）。

| 项目 | 验证基线 |
| --- | --- |
| 默认分支 | `main` @ `a0a9cc6f`（仅离线核验） |

### Git — 2026-12-27（PR #455 治理快照）

历史 Issue #258 核对基线：`main` @ `fa527ff5`（仅保留作验证参考，非当前快照）。

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `f9382b43`（完整 `f9382b438decb2e57994b32f80c6c39807ca6f7c`；2026-12-27T04:23:29+08:00 / 2026-12-26T20:23:29Z 经 `git ls-remote origin refs/heads/main` 观测；此前 #454 快照记录为 `e381b101`） |
| 已合并 PR | `#466` 于 2026-12-26T20:21:31Z 以 `f9382b438decb2e57994b32f80c6c39807ca6f7c` 合并（PR head `5adb070e`；源分支 `chore/docs-gitignore-index-pytest` 已从 origin 消失）；`#467` 于 2026-12-26T20:11:12Z 以 `c2f2598d71c1dceb741df35ae94776622b9d3d19` 合并（PR head `3bed7fbb`；源分支 `fix/453-video-cached-platform-scope` 已从 origin 消失） |
| 开放 PR（7） | `#423` 草稿、`#424` 草稿、`#455` 开放、`#456` 草稿（写入边界审计暂缓，head `8d07d19b` 未变）、`#465` 草稿（登记保留在其自身草稿 PR，head `4b6fcfba`）、`#468` 草稿 @ `da037a9e`（验收暂缓：权利边界与章节转场范围；本次不开发）、`#469` 草稿 @ `9d9c7ca9` |
| 开放 Issue | 同一快照观测到 29 个开放 Issue |
| 未执行 | 实时 GitHub 仅只读观测 PR 状态/head ref 与开放数量；不声称任何实时检查或测试通过；仓库检查仅离线完成；真实账号平台交付、真实音频/配音/数字人渲染、真实 Provider 外发与具名人工审核仍为 `NOT_RUN` |

### Git — 2026-12-27（Wave 3 治理收口）

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `0bbe073d`（#445 同步基线为 `fa527ff5`；#438 同步基线为 `118ab6a2`） |
| Wave 3 已合并 PR | `#377`、`#441`、`#442`、`#443`、`#444`、`#445`、`#438` |
| 已关闭并替代 | PR `#421` 于 2026-12-27 在 `#440`（`3e61ab64`）与 `#443`（`d3f7fb43`）落地后关闭；延期条款留在草稿 `#424`；远端分支 `b5a0e444` 保留 |
| 已关闭 Issue | `#256`、`#258` |
| 未执行 | 真实账号平台交付、真实音频/配音/数字人渲染、真实 Provider 外发与具名人工审核仍为 `NOT_RUN` |

### Git — 2026-12-27（#438 与 #441–#445 同步）

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `118ab6a2`（PR #445 同步基线为 `fa527ff5`） |

### Git — 2026-12-26（#377 复切候选）

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `d631ab4e` |

### 早期快照 — 2026-12-26（#370 基线）

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `2f5d5987` |

### 强制重渲动效镜头 — 2026-12-26（#311 离线候选）

| 项目 | 核实值 |
| --- | --- |
| 默认分支 | `main` @ `bf1a62f2`（远端只读核对） |
| 候选 | 指定镜头强制重渲，离线 FFmpeg 和适配器测试；未作真实引擎实测。 |

### Git — 2026-12-24

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `63b46a20` |

### Git — 2026-12-22

| 项目 | 核对基线 |
| --- | --- |
| 默认分支 | `main` @ `dc1620d5` |

### Git — 2026-12-20，当前默认分支

| 项目 | 核实结果 |
|---|---|
| 默认分支 | `1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e`；#356 已合入（仅文档）；[CI 50511190476](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50511190476) 三项通过。 |
### Git — 2026-12-19 视频候选基线（远端只读核对）

| Item | Observed |
|---|---|
| 默认分支 | `main` @ `f633d16bc5d03b873ec28db7f047eeffa1033ac9` |
