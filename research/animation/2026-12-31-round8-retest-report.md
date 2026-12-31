---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 8 用户全量授权后的收尾与最终交付 · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 8（授权收尾）：Remotion clip 契约、HyperFrames 0.10.75 离线 media-use、Huashu Art Motion 1.3.2、Huashu Motion 节奏、Easel 扩展、环境归位、1024 模拟录屏与最终交付（2026-12-31）

> 口径：沿用 [解耦实验设计](2026-12-31-decoupling-experiment-plan.md) 与前序 [Round 1](2026-12-31-round1-decoupling-engine-report.md)–[Round 7](2026-12-31-round7-retest-report.md)、[Codex 全引擎评估](2026-12-31-codex-all-engines-evaluation.md)。本轮全部实测于 2026-12-31 在本 worktree `feat/550-round2-material` 完成；未做的写 `NOT_RUN`，不推测、不伪造。所有成片/样片仍是**内部实验样本**：`production_ready: false`、`publish_authorized: false`、`human_review: NOT_RUN`。交付目录：`D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/final/`；过程文件：`<WORKTREE>/.scratch/spikes/round8/`（gitignored）。
>
> 本轮按用户 2026-12-31 的明确授权执行：允许安装与配置环境、允许把 `D:/Toolchains` 加入 AgentGovernance 白名单、允许升级共享 skill 与 Huashu Motion、允许用未来智能成片作为 1024 的**模拟录屏素材**。未调用 Codex；未合并 main；未自动批准 human review；未发布；未调用付费 provider；未改 `.runtime/easel/` 与 `Easel/`（本 worktree 不存在这两个目录）；未提交成片或受版权素材。

## 0. 本轮总览（逐项）

| # | 项目 | 方法一句话 | 结论 |
|---|---|---|---|
| A | Remotion clip 契约（`animation_render.py --backend remotion`，4.0.551） | `npm install --ignore-scripts --no-audit --no-fund --prefix extensions/animation-remotion` → 267 包；用 Round 3 FI FIFO 同题材数据写 3 个 clip spec（title_card / comparison / rag_flow）实渲；与 `remotion-film`（shot-spec 整片，同日重渲 + Round 3 成片）对照 | **PASS（契约可跑，3/3 EXECUTED）**；同一数据下 clip 是片段化叙事，不能替代整片；`comparison` 模板在 FI 深色 DNA 调色板下标题/结论为深色字压深底（对比度缺陷）；`rag_flow` / `title_card` 360px 可读 |
| B | HyperFrames 0.10.75 离线 media-use 验收与依赖锁 | 新增复核过的 0.10.75 依赖锁 `runtime/media-use-package-lock-0.10.75.json`（130 包、`registry.npmjs.org`）；baseline 增加 `offline_media_use_runtimes` 第二 profile（0.8.222 顶层记录原样不动）；`media_use_adapter.verify_runtime_lock` 按 lock 的 `version` 选 profile；`media_use_runtime install/lock --version`；实装 + lock + verify + selfcheck | **PASS**：0.10.75 `TRUSTED_RUNTIME`（5690 文件 / tree sha256 `31279069…`）、离线 selfcheck（adopt 1 / candidates / resolve click）通过；0.8.222 同时从同一 baseline 复核 `TRUSTED_RUNTIME`（5400 文件 / `be8e24df…`），兼容保留；双版本关系见 §3 |
| C | Huashu Art Motion 升级 1.3.x | 共享 skill store 从 1.2.0 升级到官方最新 **v1.3.2**（commit `ca7faa69…`，release manifest 520/520 摘要一致）；再应用本机浏览器回退补丁（render.py + qa.py）；仓库 adapter `UPSTREAM_VERSION` 1.3.2；新建 `projects/e2e-huashu-art-motion-r8` 用同一 17 镜 FIFO 规格重跑 | **门槛 PASS，整片交付门禁仍 FAIL → 维持 PARTIAL**：storyboard_lint 绿灯、clip_lint 17/17、官方 `qa.py` 17/17 退出码 0（1.2.0 为 17/17 退出 1 的 favicon 404 已修）；17 镜输出 SHA-256 **与 1.2.0 完全相同**（17/17）、成片 `9efff072…` 与 Round 5 相同；`deliver.py` 仍红灯（快速运动帧 0.000 < 0.035） |
| D | Huashu Motion 0.3.1 重调节奏 | 项目内重写 6 s film 的 GSAP 时间轴（连续 sweep/marquee/推近 + 开场砸入 + 结果卡砸入），经仓库 `huashu_motion_backend.py` 实渲 → `om check`（0 error / 1 warning）→ `om qa` | **PASS（`om qa` 退出 0）**：无单帧跳变、无 ≥1 s 静止、0 硬切、每秒运动 `2.1 0.8 0.6 0.6 0.9 0.4`（mean 0.9、contrast 0.62）；未升级 0.6.1（不需要） |
| E | Easel v0.3.0 扩展 | 作者 ASS（自写样式 31 cue）、`--workbench-runtime`（先修 overlay 4 个过期 digest → 验证 VERIFIED）、BGM/SFX 原生混音（本机无 #437 曲库 → 用合成测试音验证管线）、v0.2.1 回滚树查找 | 作者 ASS **PASS**（黄色 58 px 带描边，已入 ASS 样式）；`--workbench-runtime` **PASS**（输出 SHA 与 pinned 路径完全一致 `d445f7ff…`）；原生 BGM/SFX 混音**管线 PASS、素材 NOT_RUN**（合成测试音，非曲库）；v0.2.1 **NOT_RUN（本机无回滚树，8engine-eval 已记 BLOCKED）**；overlay 4 摘要已维护 |
| F | 环境归位 | AgentGovernance：`policy.json` 1.6.3 `allowedRoots += D:\Toolchains`，`layout.json` 1.2.0 `d-toolchains.agentWrite: allow`，文档/CHANGELOG 同步；新建 Manim 0.22.1 venv 到 `D:/Toolchains/manim/0.22.1`，更新 `runtime/manim.lock.json` | **PASS**：守卫决策 `allow`（`allowed:toolchains`）；布局/文件夹/守卫 3 套契约测试通过、`audit-contracts` 15/15；`manim_render.py --preflight` 无需环境变量即 `READY 0.22.1` |
| G | 1024 模拟录屏 | 以未来智能 Round 3 成片（SHA `a34a74a1…`）作**模拟录屏素材**，新建 `projects/e2e-1024-simulated-recording-r8`：sources/assets、claims、capture-plan（explanation/owned_demo 节拍）、storyboard、烧录横幅成片、`qc_video`、`real_source_duration` | **已建成并明确标注**「模拟录屏素材（来自未来智能成片），非真实线上操作录屏」；真实口径 `real_source_duration_ratio = 0.0000`（FAIL，<0.70）；假想口径（若当录屏计）`1.0000`（仅口径演示，非真实）；`qc_video` overall FAIL（仅 `real_source_ratio`/`real_source_duration_ratio` 未过，其余检查 PASS） |
| H | 本地 BGM/SFX 库（#437） | `scripts/bgm_library.py status`；检索常用路径 | **NOT_RUN**：`assert/bgm` 不存在、5 首全部 `MISSING_FILE`（0/5 usable），本机未找到任何曲库音频或 rights 记录 |
| I | 最终契约交付 | [FINAL-DELIVERY](2026-12-31-FINAL-DELIVERY.md) + `final/` 交付目录（成片/对拍样片/回执/manifest） | 已交付 |

## 1. 调研先行（本轮读到的官方事实）

| 引擎 / 项目 | 本轮事实 | 用途 |
|---|---|---|
| Remotion | `extensions/animation-remotion/package.json` 依赖 `@remotion/cli|remotion|@remotion/three 4.0.551`、`react/react-dom 18.3.1`、`three ^0.180.0`、`@react-three/fiber ^8.18.0`；`npm install` 后 267 包（317 个 lock 条目，无版本变化；lock 根仅把 `@remotion/three` 的 `^4.0.551` 同步为 `4.0.551`，与 package.json 一致）`[测]` | §2 |
| Remotion 模板 | `RagFlow`：标题 + 2–8 个有序节点 + 当前步骤/备注 + 字幕；`AnnotationCard`（annotation/comparison）：`color: palette.ink` 画在 `palette.bg` 上；`TitleCard`：`conflict/stakes/kicker`，颜色全部来自 DNA `palette_from_dna` `[读]` | §2 的对比度发现 |
| HyperFrames | 0.10.75 lock 从 `registry.npmjs.org` 生成：130 个包，`node_modules/hyperframes` integrity `sha512-7D5Hgzt…`（= baseline `import_runtime.integrity` = registry dist.integrity）；`npm ci` 在本机装 77 包、5690 文件、837 个在 `node_modules/hyperframes` 下 `[测]` | §3 |
| media-use 运行时锁 | `verify_runtime_lock` 要求 lock 的 `baseline_sha256` 等于 baseline 文件摘要，再比较 `package/version/integrity/verb_prefix/dependency_lock_sha256/entry/package_tree_sha256`，最后逐文件重算哈希并拒绝未列文件 `[读]` | §3 的 profile 选择只改“和哪个已批准 profile 比”，不放宽任何逐字段/逐字节校验 |
| Huashu Art Motion | 上游最新 release **v1.3.2**（tag `v1.3.2`，commit `ca7faa69ef7fd4e811a097ed4363d04810767157`，2026-12-11）；zip SHA-256 `0a0bb079…`；`release-manifest.json` 列出 520 个文件摘要；1.3.2 `render.py` 与 `qa.py` 仍只调 `p.chromium.launch(...)`（本机缺 `chromium_headless_shell-1223`，需要本地回退补丁）；`json.loads(sp.read_text())` 仍需 UTF-8 模式 `[测]` | §4 |
| Huashu Motion | `cli/lib/qa.js` 的阈值：每帧 96×54 灰度差 <0.25 连续 ≥1 s 记 `dead`；`flatFilm` = 时长 ≥6 且 mean <0.6 且 cuts/min <3；`opening.flat` = 时长 ≥6 且（前 5 s 峰值 <1.5 或前 5 s 有 ≥1.5 s 静止）；pop = 相邻帧差均 >6 且隔帧 <min/3 `[读]` | §5 |
| Easel | `assemble_easel._run_impl` 对 `.ass` 直接走作者样式（`--sub-size` 与 authored ASS 同时给会被拒）；`_mix_native_tail` 需要 `shots[].audio_mode == "native"` 且有旁白，`bgm` + `bgm_volume` + `sfx[{file, at, volume}]`，以 `PINNED_NATIVE_BED_LOCAL_MIX` 混音 `[读]` | §6 |
| Easel workbench | `verify_overlay(profile_mode="generated")`：上游基线 + overlay 文件 + `generated_profiles.digests`（必须覆盖两账号×6 文件、并与当前 DNA 投影逐字节一致）`[读]` | §6 的 4 个过期摘要 |

---

## 2. A：Remotion clip 契约（`animation_render.py --backend remotion`，4.0.551）

- **安装**：`npm install --ignore-scripts --no-audit --no-fund --prefix extensions/animation-remotion`（`runtime/remotion.lock.json` 记录的安装命令；退出 0，267 包，11 s）。`extensions/animation-remotion/package-lock.json` 一行变化：`@remotion/three` 由 `^4.0.551` → `4.0.551`（npm 按 package.json 的精确 pin 同步根条目，全部 317 个包版本不变）。`node_modules` 被 gitignore，不提交。
- **同题材/同数据 clip specs**（`projects/e2e-remotion-three/motion/r8-fi-*.json`，数据取自 Round 3 FI FIFO shot spec：`text.headline/subtext/kicker`、`data.rows/verdict`、`caption` 语义；`purpose=test`，account `x-superplay-future-intelligence`）：
  - `r8-fi-title.json`（`title_card`，3 s）：conflict「排第二，要等多久？」stakes「只多等 2 秒？先看一号服务多久」kicker「X超玩 · 未来智能」
  - `r8-fi-cmp.json`（`comparison`，4 s）：A 等 3s vs B 等 5s，callout「到达相同 · 等待多 2 秒」
  - `r8-fi-rag.json`（`rag_flow`，6 s）：4 个有序状态（二号 1s 到达·排队 → 一号在服务·接 4s → 实验 A 等 3s → 实验 B 等 5s）+ `focus_notes` + `focus_weights`
- **命令**：`python scripts/animation_render.py projects/e2e-remotion-three --render --spec motion/r8-fi-<x>.json --placement-id R8-<X> --asset-id r8-fi-<x> --account x-superplay-future-intelligence --purpose test --json` → **3/3 `EXECUTED`**（不再是 Round 7 的 `BLOCKED/RUNTIME_MISSING`）。回执 `projects/e2e-remotion-three/receipts/animation-r8-fi-*.json`（`contentops.animation-clip-receipt/v1`，`backend remotion 4.0.551`、`technical_qc TECHNICALLY_CHECKED`、`generated true`、`evidence_capable false`、`production_ready false`、`publish_authorized false`、`human_review PENDING_FOUNDER_REVIEW`）。

| clip | 帧 / 时长 | 规格 / 色彩 | 音频 | 5 fps 活跃 / 最长近静止 / 平均 MAD / 大跳切 | `video_eval`（无账号） | 360px 目检 |
|---|---|---|---:|---|---|---|
| `r8-fi-title`（title_card, 3 s） | 90 / 3.000 s | 1080×1920 / 30 fps / h264 yuv420p / bt709×3+tv | 无 | 3/14 = 0.214 / 1.4 s / 0.214 / 0 | FAIL（仅 `audio_present` FAIL=静音片段；`active_frame_ratio` PARTIAL；其余 NOT_RUN） | 开场 fade-in 后红字冲突标题 + 青色横线 + 灰白 stakes + 底部「测试用途 · 技术样片」横幅；可读；**下半屏约 50% 空白**，信息量低 |
| `r8-fi-cmp`（comparison, 4 s） | 120 / 4.000 s | 同上 | 无 | 2/19 = 0.105 / 3.4 s（0.4 起）/ 2.02 / 2 | FAIL（`audio_present`；`static_hold_limit` PARTIAL；`active_frame_ratio` PARTIAL） | **标题「实验 A vs 实验 B」与 callout「到达相同 · 等待多 2 秒」是 `palette.ink`(#202B31) 画在 `palette.bg`(#0F1117) 上，360px 几乎不可见**（对比度约 1.3:1）；两张白卡 A/B 可读；三卡片占满上半屏，下方大空 |
| `r8-fi-rag`（rag_flow, 6 s） | 180 / 6.000 s | 同上 | 无 | 3/29 = 0.103 / 2.2 s（3.6 起）/ 0.195 / 0 | FAIL（`audio_present`；`active_frame_ratio` PARTIAL） | 浅底深字：标题 + 4 节点 + 当前步骤高亮 + 备注 + caption，全部可读；**节点间只有激活色变化的静态版式，2.2 s 内无新像素** |

- **与 `remotion-film`（shot-spec 整片）对照**：
  - 同日用 4.0.551 重渲 Round 3 FI shot spec：`CONTENTOPS_REMOTION_ROOT=D:/Toolchains/remotion/4.0.551 python scripts/engine_render.py --engine remotion-film --spec <FI shot spec> --out-dir .scratch/spikes/round8/remotion-film/out --output fi-remotion-film-r8.mp4 --json` → `EXECUTED`（`950.5 s`；`fi-remotion-film-r8.mp4` SHA `91bd5727…`，1547 帧 / 51.566 s，bt709×3+tv，无音轨；回执 `inputs_sha256 87ab3ea5…`）。与 Round 3 `remotion-film` 成片（`3836d106…`，1547 帧 / 51.567 s，带旁白）逐点 270×480 灰度 MAD：t=2/10/20/30/45/51 s = 0.193/0.150/0.151/0.164/0.165/0.157（≈0.15–0.19/255，视觉等价）；活动度同为 130/257、最长 1.0 s、mean MAD 0.442 vs Round 3 的 0.444。字节 SHA 不同的原因是纯画面 vs 成片容器 + 编码差异，不是内容差异。
  - `remotion-film` 整片 `video_eval` PARTIAL（仅 `loudness_advisory`），5 fps 活跃 50.6%、最长 1.0 s；clip 只能承载 3–6 s 片段（模板内容固定：标题卡/对比卡/步骤流），**无旁白、无字幕轨、无跨镜连续性**（`rag_flow` 最长 2.2 s 静止，`comparison` 3.4 s）。
- **结论**：**clip 契约 PASS（可跑、可复现、无静默替换）**；与 `remotion-film`（shot-spec 整片）不是同一契约：整片用 `engine_render.py --engine remotion-film`，片段用 `animation_render.py --backend remotion`。**新发现**：`AnnotationCard`（annotation/comparison）用 `palette.ink` 同时做文字色和底色，对 DNA 深底（bg `#0F1117`、ink `#202B31`）不成立——若 FI 用 comparison/annotation，必须改用浅底或改模板（本轮未改模板，记入待修）。

---

## 3. B：HyperFrames 0.10.75 离线 media-use 验收、依赖锁与双版本关系

### B1 变更（代码 + 数据 + 测试）

| 文件 | 变更 |
|---|---|
| `runtime/media-use-package-lock-0.10.75.json`（新） | 复核过的 0.10.75 依赖锁：`lockfileVersion 3`、根 `contentops-hyperframes-verify`、`hyperframes: 0.10.75`、130 个包全部 `registry.npmjs.org`，交付字节（LF 规范化后，与仓库提交一致）SHA-256 `da2b596a…`（npm 在 Windows 上首次写出 CRLF 版本 `9c92a9bd…`，提交前规范为 LF 并把 baseline 摘要更新为 `da2b596a…`） |
| `runtime/media-use-runtime-baseline.json` | **顶层 0.8.222 记录原样未动**（version / integrity / dependency_lock_sha256 / package_tree_sha256 / entry / verb_prefix / policy / approval 2026-10-31）。新增 `offline_media_use_runtimes`（1 项，0.10.75：package/integrity `sha512-7D5Hgzt…`/`dependency_lock_file`/`dependency_lock_sha256`/`package_tree_sha256 31279069…`/entry/verb_prefix/policy/approval 2026-12-31，含 scope 与 evidence）与 `runtime_profiles_note`（双版本关系）。`import_runtime`（0.10.75 渲染/导入身份）保持原样。 |
| `src/contentops/media/media_use_adapter.py` | 新增 `RUNTIME_PROFILE_FIELDS` + `approved_runtime_profiles(baseline)`；`verify_runtime_lock` 先按 lock 的 `version` 选唯一 profile，再对该 profile 逐字段比对 `package/version/integrity/verb_prefix/dependency_lock_sha256/entry/package_tree_sha256` 并做逐字节重扫。**没有放宽任何校验**：未批准的 profile / 版本不属于任何 profile / 借用另一 profile 的 tree digest 都拒绝。 |
| `scripts/media_use_runtime.py` | `_profile(baseline, version)`；`install --version`、`lock --version` 按 profile 取 version/integrity/lock 文件/tree digest；默认（不给 `--version`）仍是 0.8.222 顶层记录。 |
| `tests/test_media_use_adapter.py` | 新增 7 个测试（57 → 64；suite 64/64 通过；含 1 个 committed-baseline 测试）：第二 profile 独立验签、不能借用第一 profile 的 tree digest、未批准第二 profile 拒绝、未知版本拒绝、integrity 不符拒绝、CLI 选 profile、**committed baseline 保持 0.8.222 并新增 0.10.75 profile（含 lock 文件摘要与 import_runtime integrity 一致性）**。 |

### B2 实测

| 项 | 结果 |
|---|---|
| 0.10.75 install | `python scripts/media_use_runtime.py install --version 0.10.75 --runtime-dir D:/Toolchains/hyperframes/0.10.75 --node "C:/Program Files/nodejs/node.exe"` → `INSTALLED`（`package_lock_sha256 da2b596a…`，problems []）。`npm ci` 该目录：77 包、5690 文件 |
| 0.10.75 lock + verify | 规范化 LF 并更新 baseline 摘要为 `da2b596a…` 后重跑 `install --version 0.10.75` + `lock --version 0.10.75 ... --out D:/Toolchains/hyperframes/runtime-lock-0.10.75.json` + `verify` → `TRUSTED_RUNTIME`，`package_tree_sha256 31279069…` = baseline，file_count 5690（机器锁在 `D:/Toolchains/hyperframes/`，不提交）；selfcheck 重跑仍 `ok true` |
| 0.10.75 离线 selfcheck | `selfcheck --lock <0.10.75 lock> --project <临时项目>` → `ok true`：adopt 1（`image_001`）、candidates `["image_001"]`、resolve `sfx/click` → `bundled` `sfx_001`，`importable true`，status `available true` `runtime_state TRUSTED_RUNTIME`、`skill_commit f2358315…` |
| 0.8.222 兼容复核 | 用同一 baseline 的顶层 profile：`install`（到隔离临时目录 `D:/Temp/AI-Agents/claude/550-round8/hf-runtime-0.8.222`，lock `2225ab6d…`，problems []）→ `lock` → `TRUSTED_RUNTIME`（5400 文件，`package_tree_sha256 be8e24df…` = baseline）= 与 2026-10-31 批准记录一致 |
| 相关测试 | `tests/test_media_use_adapter.py` 全部通过；`tests/test_hyperframes_import.py` 42/42、`tests/test_m5_media_use_workflow.py` 38/38、`tests/test_easel_runtime_safety.py` 19/19、`tests/test_skill_router_capabilities.py` OK |
| 0.10.75 CLI 仍可用 | `node D:/Toolchains/hyperframes/0.10.75/node_modules/hyperframes/bin/hyperframes.mjs --version` → `0.10.75`；`engine_render.py --probe hyperframes`（设 CLI 环境变量）→ `version 0.10.75`（仍需 GSAP 文件等其他依赖才 `available`） |

### B3 双版本关系（写进 baseline 的 `runtime_profiles_note`）

- **0.8.222**：顶层记录 = 2026-10-31 原始离线 media-use 基线（未改动字节字段），仍被同一接口接受；它是"默认 profile"（不给 `--version` 时使用）。
- **0.10.75**：`offline_media_use_runtimes` 第二 profile（2026-12-31 批准），只增加**离线 media-use 运行时角色**（adopt/candidates/resolve/import_record）；0.10.75 的渲染/导入身份仍由 `import_runtime`（Round 6 批准）承担；两者共用一个 `integrity` 与同一 release。
- 一个机器锁只能匹配**一个** profile（按 lock 的 `version`）；profile 之间不能借用 tree digest 或 dependency lock。批准状态仍由 baseline 文件内的人工 approval 记录决定；改 baseline → 旧锁的 `baseline_sha256` 失效（RUNBOOK 规则不变）。

---

## 4. C：Huashu Art Motion 升级 1.3.2

- **升级**：宿主共享 skill store `<HOME>/.agents/skills/huashu-art-motion` 1.2.0（备份到 `D:/Temp/AI-Agents/claude/550-round8/huashu-art-motion-1.2.0-backup`，462 文件，tree `cbe18b13…`）→ 官方 tag v1.3.2 完整发布树（521 文件，`release-manifest.json` 520/520 摘要一致，tree `94a79873…`）。随后按 `LOCAL-PATCH.md` 应用本机回退补丁：`scripts/engine/render.py` 与 `scripts/qa.py` 的 `p.chromium.launch(...)` 先试 bundled Playwright Chromium，失败再 `channel: chrome` / `msedge`（本机没有 `chromium_headless_shell-1223`，1.3.2 直接启动会报 “Executable doesn't exist at …chromium_headless_shell-1223…”）。补丁后 tree（排除 `__pycache__`）522 文件 `7a58e144…`。
- **仓库记录**：`runtime/skill-registry.json` 的 `x-superplay-huashu-motion.runtime_skill_version` 1.2.0 → **1.3.2**；新增 `runtime/huashu-art-motion.lock.json`（`contentops.huashu-art-motion-lock/v1`：tag v1.3.2、commit `ca7faa69…`、zip SHA-256、manifest 520 校验、tree sha256、local patch 说明与 Round 8 证据）；`scripts/huashu_motion_adapter.py` `UPSTREAM_VERSION = "1.3.2"`。
- **仓库适配层实测**（新项目 `projects/e2e-huashu-art-motion-r8`，与 Round 5 完全相同的 17 镜 `motion/huashu/shot-01..17.json`、storyboard、script、claims、source refs）：
  - `--preflight` → `READY`，runtime `huashu-art-motion 1.3.2`，`skill_md_sha256 0865cc27…`（= release manifest），`renderer_sha256 1519ab45…`（未补丁 1.3.2）；补丁后 `343a61bf…`。
  - `--render` 17 次 → **17/17 `EXECUTED`**（6.7–15.6 s/镜；回执 `skill_version 1.3.2`、`generated true`、`evidence_capable false`、`technical_qc.approved true`、`production_ready false`、`publish_authorized false`）。

| 检查 | 1.2.0（Round 5） | 1.3.2（Round 8） |
|---|---|---|
| `storyboard_lint.py`（同一镜头表） | 绿灯 | **绿灯**（17 镜 / 51.567 s / 文字主导 0 镜） |
| `clip_lint.py` 17 镜 | 17/17 通过 | **17/17 通过**（0 非零） |
| 官方 `qa.py` 17 镜 | **17/17 退出码 1**（favicon 404 page_error） | **17/17 退出码 0**（favicon 修复生效）；每镜 `运动 0.21–0.96%`、`静止帧对 0–66.3%`（t3 柱图镜最高）、`跳变 0`、`镜头事件 0`、`框景 0`；`确定性 ✗` 仍在（2–50，与 1.2.0 同类：QA 自身的冷帧抓取差异；渲染本身逐字节确定，见下） |
| 17 镜输出 SHA-256 | Round 5 记录 | **17/17 与 Round 5 完全相同**（shot-01 `fd5972e9…` 等）→ 1.3.2 对这套规格**输出字节等价** |
| 11 秒级重渲确定性 | Round 5：同 spec 两次挤出 `fd5972e9…` | 1.3.2 仍 `fd5972e9…`（与 1.2.0 相同 → 跨版本确定） |
| 拼接 + FI 旁白合成 | 纯画面 `c2dc11fd…`、成片 `9efff072…` | **完全相同**：纯画面 1547 帧 / 51.567 s `c2dc11fda1b459d9…`；成片 `9efff07234319a7d…`，bt709×3+tv，AAC 48k 单声道，−21.1 LUFS / −1.9 dBTP |
| `video_eval`（FI） | PARTIAL（仅响度建议） | **PARTIAL**（同上）；5 fps 活跃 201/257 = 78.2%、最长 1.6 s（33.0）、平均 MAD 1.219、大跳切 2 |
| 官方 `deliver.py` 门禁 | **红灯，不交付**（快速运动帧 0.000 < 0.035） | **仍红灯，不交付**：快速运动帧 0.000 < 0.035；68% 帧只是缓慢漂移；硬切 2、淡化 0；死背景/慢漂等报告同 1.2.0 型 |

- **结论（保留 PARTIAL）**：升级到 1.3.2 解决了 1.2.0 的 favicon 404 导致官方 QA 17/17 失败的问题（现 17/17 退出 0），且渲染与合成输出逐字节不变（跨版本确定性、兼容）；但**官方整片交付门禁仍红灯**（快速运动帧占比 0），与 1.2.0 相同——**整片交付维持 FAIL / PARTIAL**。白板单镜仍只适合按单镜审片专项试用；未改规格去迎合门禁（本轮不动镜头表与 spec 内容）。

---

## 5. D：Huashu Motion 0.3.1 节奏重调（`om qa` 通过）

- **方法**：复制 Round 6 film 到新项目 `projects/e2e-huashu-motion-r8/motion/huashu-motion/fifo-film-v2/`，重写 `index.html` 的 GSAP 时间轴（同样 6.0 s / 1080×1920 / 30 fps 静音）：
  - 全程连续运动：`#glow` 径向光斑漂移+放大（6 s）、`#sweep` 高亮扫过（2.6 s×2）、`#lane` 跑马灯条匀速横移（6 s）、`#world` 整体推近 1.0→1.07；
  - 开场砸入（0–0.55 s）：headline `scale 1.9→1` / `y -170→0` 0.44 s、kicker `x -300→0`、subline `x -260→0`、stage `scale 1.18→1 y 120→0`、四张节点卡分别从 ±430 px / y 270 滑入、wait 卡 `back.out` 弹入；
  - 中段（1.6–4.2 s）：进度条两段填充、queue/wait 卡呼吸缩放、serve 边框变色；
  - 结果（4.3–5.0 s）：结果卡 `opacity/y 230/scale 0.82 → 1` 砸入 + wait 卡高亮；末尾仍有持续 sweep/推近/边框颜色过渡，不留 empty hold。
- **渲染**：`python scripts/huashu_motion_backend.py projects/e2e-huashu-motion-r8 --film motion/huashu-motion/fifo-film-v2 --asset-id huashu-motion-r8 --placement-id R8-01 --account-id x-superplay-future-intelligence --expected-duration 6.0`（`CONTENTOPS_HUASHU_MOTION_RUNTIME=D:/Toolchains/huashu-motion/0.3.1`，git commit `52467f99…` 与 `runtime/huashu-motion.lock.json` 一致）→ `EXECUTED`，回执 `projects/e2e-huashu-motion-r8/receipts/huashu-motion-huashu-motion-r8.json`（runtime 0.3.1 / commit `52467f99…`，`technical_qc` h264 1080×1920 30fps 6.0 s，bytes 2,212,946，`elapsed_s 24.6`）。产物 `projects/e2e-huashu-motion-r8/assets/generated/huashu-motion/huashu-motion-r8.mp4`。
- **官方检查**：`node cli/om.js check <film> --source --json` → 0 error，1 warning `no-real-material`（示意图，不是产品实拍，预期）；`node cli/om.js qa <mp4>` → **退出码 0**：

```
1080×1920  30.00 fps  6.00 s
✓ no single-frame pops
✓ no stretch of ≥1 s without motion
· 0 hard cut(s)  (average shot 6.0 s)
· motion per second: 2.1 0.8 0.6 0.6 0.9 0.4  (contrast 0.62)
```

- `om qa` 判据对照：`dead` 无（每帧差 ≥0.25）；`flatFilm` 否（mean (2.1+0.8+0.6+0.6+0.9+0.4)/6 = 0.9 ≥ 0.6）；`opening.flat` 否（前 5 s 峰值 2.1 ≥ 1.5，无 ≥1.5 s 静止）。对比 Round 6：`still 2.13–4.43s / 4.63–5.97s`、`motion per second 0.2 0.2 0.1 0 0.2 0`、`mean 0.12`、`flat opening`、`barely moves` 全部消除。
- **0.6.1 升级**：未执行（`om qa` 在 0.3.1 已通过，升级条件不成立，保持 `NOT_RUN` 并在清单中注明）。渲染器仍写 "Made with huashu-motion" 尾签（许可/署名行为，未关闭），颜色元数据仍只有 space(range)=bt709/tv、无 primaries/transfer（0.3.1 已知问题，与 Round 6 相同）。

---

## 6. E：Easel v0.3.0 扩展评估

### E1 作者 ASS（自写样式）

- 自写 `authored-1024.ass`：31 cue（由 1024 `zh.srt` 逐条转为自有样式：PlayRes 1080×1920、`Style: R8Auth,Noto Sans CJK SC,58,&H0038E5FF,…,Bold,-1,Outline 3,Shadow 1,Alignment 2,MarginL/R 60,MarginV 170`；主色 `&H0038E5FF` = 亮黄）。storyboard：`subtitle: authored-1024.ass`，单镜 1024 纯画面（46.066667 s）+ `voice.wav`。
- `assemble_easel._run_impl` → **`OK` / `subtitles_burned: true`**，`subtitle_burn_evidence.method easel_ffmpeg_srt_burn/v1`、`srt_sha256 = authored ASS SHA`、`layout_advice NO_ESTIMATED_PRESSURE (31 cue, 54 px)`；输出 `cand-e8-authored-ass-1/final/easel.mp4`：1382 帧 / 46.067 s / 1080×1920 / h264 yuv420p / bt709×3+tv / AAC 48k 双声道 / −21.7 LUFS / −5.0 dBTP（与 Round 7 E1 SRT 路径同型，但字幕由 ASS 自带样式决定）。
- 360px 目检（t=30.5 s）：底部居中显示黄色加粗带黑描边的自写 ASS 字幕「数字只说变化，」；与 SRT 路径的默认白字不同 → **作者 ASS 样式被原样保留**。`--sub-size` 与 authored ASS 同时给出会被 `assemble_easel` 明确拒绝（`authored ASS owns its styles`，读码确认，未实测）。

### E2 `--workbench-runtime` + overlay 4 个过期摘要

- 维护 `runtime/easel-workbench-overlay.json`：`overlay.digests` 有 4 项与当前 DNA 投影（`easel_profile.build_profile`）及已装 workbench 字节不一致 → 更新为投影值：`profiles/x-superplay-1024/platforms.md 79e3705a→6fe01c00`、`.../style.md 5293f2a7→e517e044`、`profiles/x-superplay-future-intelligence/platforms.md 576e171e→fa5b9090`、`.../style.md e7bfa1bf→05f820cd`（`generated_profiles.digests` 原本已是新值；本轮只是把 `overlay.digests` 对齐并加 `digests_note`）。
- `resolve_easel.resolve_easel_workbench()`（`CONTENTOPS_EASEL_WORKBENCH=<worktree>/.runtime/easel-v030`）→ **`VERIFIED`**（`profile_mode generated`、`upstream_source pinned_local_tree_cache`、上游 tree blob 1073），不再 BLOCKED。
- `assemble_easel._run_impl(..., workbench_runtime=True)`（同 1024 单镜 + `zh.srt`，控制 = Round 7 E1）→ **`OK`**，`upstream` 指向 workbench 的 `skills/builtin/auto-short-video/scripts/assemble.py`，`subtitles_burned true`；输出 `d445f7ff5cfe…` **与 Round 7 E1（pinned 路径）逐字节相同**（回执 `render_plan_sha256 870e8fd4…`、`output_sha256 d445f7ff…`）→ workbench-runtime 路径在摘要修好后可用且不改变结果。
- 测试：`tests/test_easel_workbench_overlay.py` 46/46、`test_easel_workbench_rebuild.py` 5/5、`test_easel_engine.py` 7/7、`test_easel_pins.py` 14/14、`test_easel_runtime_safety.py` 19/19 通过。

### E3 BGM / SFX（原生混音管线；曲库素材 NOT_RUN）

- 本机 `#437` BGM 库不可用（见 §9）→ 用**合成测试音**验证管线（明确不是曲库/授权素材）：8 s 1080×1920 native shot（1024 纯画面前 8 s + 440 Hz tone AAC）、8 s 旁白（1024 voice 前 8 s）、BGM 220 Hz 低音量 wav、SFX 1200 Hz 0.12 s wav。
- storyboard：`shots:[{video, duration 8.0, audio_mode:"native"}]`、`narration`、`bgm`、`bgm_volume 0.18`、`sfx:[{file, at:2.0, volume:0.6}]` → `_run_impl` → **`OK`**（6.4 s），`audio_mix.mode = PINNED_NATIVE_BED_LOCAL_MIX`（48000 Hz、384000 samples = 8.0 s），`audio_mix.timeline.code MIX_AUDIO_SPAN_OK`、`bgm_timeline.code BGM_AUDIO_SPAN_OK`（picture 0.033–8.033 s，audio 0–8.0 s，missing_tail 0.033 s ≤ 0.12 s 容差）；输出 240 帧 / 8.033 s / bt709×3+tv / AAC 48k 双声道 / −21.1 LUFS / −5.5 dBTP。→ **混音管线行为可测且正常**；真正曲库素材仍 `NOT_RUN`。

### E4 v0.2.1 回滚树

- 本机未找到 v0.2.1（`resolve_easel.py --offline --engine v0.2.1` 记录 `.runtime/easel` 缺失；Round 1 前的 `8engine-eval` 也记 `easel-v021` 为 `BLOCKED / NOT_RUN`）。本轮仅只读检索（项目/输出/临时/工具链/归档的 easel* 目录），无 v0.2.1 树 → 维持 **NOT_RUN（无回滚树）**；未安装，未伪造。

---

## 7. F：环境归位（AgentGovernance 白名单 + Manim venv）

- **AgentGovernance（D:/AgentGovernance，已持治理锁修改）**：
  - `config/policy.json` → `1.6.3`：`allowedRoots` 增加 `D:\Toolchains`（现 9 根）。
  - `config/layout.json` → `1.2.0` / `updated 2026-12-31`：`d-toolchains.agentWrite: deny → allow`（与 allowedRoots 双向相等，`tests/test-layout-contract.py` 强制），notes 记录本次授权范围（仅 `<tool>\<version>` 或 `<pm>-global` 的安装/移动）。
  - `AGENT_FILESYSTEM_POLICY.md` → 1.3.1（规则 2 补一句：自 2026-12-31 起守卫允许在 `D:\Toolchains` 内写入；仍按放置契约）；`docs/GOVERNANCE_AND_SECURITY.md` 9 根对照表；`AGENTS.md`/`CLAUDE.md`/`README.md`/`docs/ARCHITECTURE.md`/`docs/README.md` 版本号同步；`CHANGELOG.md` 增加条目。按日期命名的历史设计记录未改写。
  - 验证：guard `Write` 到 `D:\Toolchains\manim\0.22.1\note.txt` → `{"decision":"allow","rule":"allowed-path","category":"allowed:toolchains"}`（修改前为 `deny / outside-approved-roots`）；`tests/test-layout-contract.py` 23/23、`test-folder-governance-contract.py` 6/6、`test_filesystem_guard.py` 27/27；`bin/audit-contracts.ps1` 15/15 PASS；治理锁已释放。
- **Manim**：新建干净 venv（不搬旧 venv，避免 `pyvenv.cfg`/脚本路径陈旧）`python -m venv D:/Toolchains/manim/0.22.1 && D:/Toolchains/manim/0.22.1/Scripts/python.exe -m pip install manim==0.22.1` → `python -m manim --version` = `Manim Community v0.22.1`（Python 3.13.15）。`runtime/manim.lock.json`：`venv_path/venv_python/create_command` 更新到新路径，记录 `installed_at 2026-12-31`、placement 说明（旧 2026-11-17 路径已失，Round 6/7 的临时 venv 仍在 `D:/Temp/AI-Agents/claude/550-round6/manim-venv-0.22.1` 留作对照）。
- 验证：**不设 `CONTENTOPS_MANIM_PYTHON`** 时 `python scripts/manim_render.py projects/e2e-p3-manim --preflight --json` → `READY`（backend manim、version 0.22.1）；`tests/test_manim_integration.py` 22/22、`test_manim_extensions.py` 30/30。

---

## 8. G：1024 模拟录屏（明确标注，非真实）

- **授权原文**：用户「1024 的录屏，可以先使用未来智能制作的视频作为录屏素材来模拟完成后续视频的制作」。
- **素材**：未来智能 Round 3 成片 `x-superplay-future-intelligence-fifo-film-r3-hyperframes-0.10.75-2026-12-31.mp4`，SHA-256 `a34a74a18cbd036a6db2b7a74268d50d4fcaf0edc7b271d03e473266418d1115`（1547 帧 / 51.567 s / hyperframes 0.10.75；复制件在项目 `assets/received/`，校验一致）。
- **项目** `projects/e2e-1024-simulated-recording-r8`（account `x-superplay-1024`，`simulated_recording: true` / `real_recording: false`）：
  - `sources/simulated-recording-source.json`：素材来源、SHA、旁白（Round 3 1024 `voice.wav` / `zh.srt`，SHA 记录）与标签。
  - `sources/assets.json`：`sim-recording-fi-r3`（type `SIMULATED_RECORDING`、`permission CREATED_BY_OWNER`、`generated true`、`evidence_capable false`、`simulated_recording true`、`real_recording false`、`label = 模拟录屏素材（来自未来智能成片），非真实线上操作录屏`）与成片登记 `sim-recording-1024-final`（`SIMULATED_RECORDING_EDIT`，同标记）。
  - `script/claims.json`：`C-SIM-01`「本片画面为模拟录屏素材（来自未来智能成片），非真实线上操作录屏。」（claim_basis 标 TEST_ONLY，非生产 claim）。
  - `script/capture-plan.json`：`contentops.capture-plan/v1`，account 1024、`recording_policy ALLOWED_CROPPED`、31 个节拍全部 `evidence_need: explanation` / `route: demo`（`owned_demo` 表面，**没有任何 direct_observation 录屏节拍**）；`validate_capture_plan` → `[]`；顶层 `simulated_recording true` / `real_recording false` 与说明。
  - `script/storyboard.json`：单镜 `source_type: simulated_recording`（不是 `screen_recording`）、`simulated_recording true`、`real_recording false`、带 label。
  - `script/script.json`：31 行（1024 旁白文本 + 同一 claim）。
- **成片**：`final/simulated-recording-1024-r8.mp4` —— 取未来智能 Round 3 成片前 46.066667 s 的**画面**（静音）+ 1024 Round 3 旁白（voice.wav）+ 1024 `zh.srt` 字幕 + **全程烧录横幅**「模拟录屏素材（来自未来智能成片）· 非真实线上操作录屏」（顶部黑带白字，32 px）。1382 帧 / 46.067 s / 1080×1920 / h264 yuv420p / bt709×3+tv / AAC 48k 单声道 / −21.7 LUFS / −2.0 dBTP；5 fps 活跃 143/229 = 62.4%、最长 1.0 s、大跳切 0；`video_eval`（1024）= PARTIAL（仅 `loudness_advisory`）；SHA-256 `0689faf7…`。360px 帧可见横幅与字幕。
- **`real_source_duration` 口径**（`receipts/real-source-duration-simulated.json`）：

| 口径 | kind | 结果 |
|---|---|---|
| **真实（honest）** | `simulated_recording`（+ assets `generated true / evidence_capable false`） | **`FAIL`**，`real_source_duration_ratio = 0.0000`（real 0.0 s / output 46.067 s / 需 32.247 s，min 0.70） |
| **模拟（假想口径，仅演示）** | 若把它当作 `screen_recording` 且资产视为真实录屏 | `PASS`，**`1.0000`**（46.067/46.067 s）——**不是真实比例，不得对外当作真实素材数据** |

- **`qc_video`**：`python scripts/qc_video.py projects/e2e-1024-simulated-recording-r8 --video simulated-recording-1024-r8.mp4` → 退出 1、`overall FAIL`：仅 `real_source_ratio`（0.0，WARN）与 `real_source_duration_ratio`（0.0，FAIL）未过；`video_decode`/`av_decode`/`audio_present`/`resolution`/`duration_range`/`color_metadata`/`storyboard_exists` 等 PASS。回执 `receipts/qc-report-simulated-recording-1024-r8.json|.md`。
- **结论**：1024 的"录屏素材"槽位以**模拟素材**跑通链路（sources → claims → capture-plan → storyboard → 成片 → qc → real_source_duration），全链路每处都标注「模拟录屏素材（来自未来智能成片），非真实线上操作录屏」；**真实素材比例仍为 0%**，正式生产仍被 70% 真实素材门禁拦住（符合预期）。

---

## 9. H：本地 BGM/SFX 库（#437）

`python scripts/bgm_library.py status` → `BGM library: <worktree>/assert/bgm (missing)`，`State: NO_USABLE_TRACK (0/5 usable)`，5 首（the-king / winning-game / among-the-stars / lifetime / coming-days）全部 `MISSING_FILE`（库根目录缺失、rights 记录缺失）。`CONTENTOPS_BGM_LIBRARY` 未设置；在 `D:/Projects/X-SuperPlay-ContentOps`、`D:/Data`、`D:/AI-Outputs`、`D:/Temp/AI-Agents` 浅层检索 `*.rights.json` 与这 5 首音频，0 命中。→ **NOT_RUN（无可用曲目）**；没有给最终成片试用曲库 BGM；E3 只用合成测试音验证了 Easel 混音管线。

---

## 10. 本轮运行的门禁/测试与 NOT_RUN

**已运行并通过**：`tests/test_media_use_adapter.py`（全部）、`test_hyperframes_import.py` 42/42、`test_m5_media_use_workflow.py` 38/38、`test_easel_runtime_safety.py` 19/19、`test_skill_router_capabilities.py` OK、`test_m5_motion_integration.py` 112/112、`test_manim_integration.py` 22/22、`test_manim_extensions.py` 30/30、`test_animation_backend.py` 47/47、`test_easel_engine.py` 7/7、`test_easel_pins.py` 14/14、`test_easel_workbench_overlay.py` 46/46、`test_easel_workbench_rebuild.py` 5/5、`test_real_source_duration.py` 22/22；`scripts/check_skill_references.py` 5 skills 全部一致；AgentGovernance：`test-layout-contract.py` 23/23、`test-folder-governance-contract.py` 6/6、`test_filesystem_guard.py` 27/27、`audit-contracts.ps1` 15/15；`python scripts/dev_check.py` 结果见提交/CI（本报告写入后运行）。

**NOT_RUN**：Huashu Motion 0.6.1 升级（0.3.1 已过 `om qa`）；Easel v0.2.1 回滚树（本机无树）；本地 BGM/SFX 曲库试用；Remotion `technical_3d_explainer` / `recording_mark` clip 新规格（未测，沿用 Round 6/7 结论）；HyperFrames 0.10.75 离线 media-use 的 Linux/no-egress 复测（只在 Windows 本机做了真实 CLI 验收）；具名人类带声评审、真机安全区、发布。

---

## 11. 交付与复跑命令

交付目录 `D:/AI-Outputs/X-SuperPlay-ContentOps/2026-12-31/final/`（`manifest.json` 记录全部文件 SHA-256 / 字节）：

- `candidates/`：FI 与 1024 的 R3 三引擎成片 6 条（最佳完整候选：`fi-best-hyperframes-0.10.75.mp4`、`1024-best-hyperframes-0.10.75.mp4`）及 `receipts/` 回执；
- `compare/`：`fi-same-beat-3way-compare.mp4`、`1024-same-beat-3way-compare.mp4`（同一时间轴 3 引擎并排，1080×640，带旁白）；
- `round8/remotion-clips/`（3 个 clip + 回执）、`round8/huashu-motion/`（成片、adapter 回执、om-qa/om-check、film HTML）、`round8/huashu-art-motion/`（1.3.2 成片/纯画面、eval、assembly、deliver-gate、adapter 日志、qa 日志、clip_lint 汇总）、`round8/1024-simulated-recording/`（模拟录屏成片、qc 报告、ratio 记录、capture-plan、claims、assets）；
- `receipts/`：Round 8 eval/render/remotion-film/easel 回执与 authored ASS；
- `docs/`：本报告与 FINAL-DELIVERY 副本。

```bash
# A：Remotion clip
npm install --ignore-scripts --no-audit --no-fund --prefix extensions/animation-remotion
python scripts/animation_render.py projects/e2e-remotion-three --render --spec motion/r8-fi-rag.json \
  --placement-id R8-RAG --asset-id r8-fi-rag --account x-superplay-future-intelligence --purpose test --json
# B：HyperFrames 0.10.75
python scripts/media_use_runtime.py install --version 0.10.75 --runtime-dir D:/Toolchains/hyperframes/0.10.75 --node "C:/Program Files/nodejs/node.exe"
python scripts/media_use_runtime.py lock --version 0.10.75 --runtime-dir D:/Toolchains/hyperframes/0.10.75 --node "C:/Program Files/nodejs/node.exe" --out D:/Toolchains/hyperframes/runtime-lock-0.10.75.json
python scripts/media_use_runtime.py selfcheck --lock D:/Toolchains/hyperframes/runtime-lock-0.10.75.json --project <tmp-project>
python tests/test_media_use_adapter.py
# C：Huashu Art Motion 1.3.2（共享 skill 已升级）
python scripts/huashu_motion_adapter.py projects/e2e-huashu-art-motion-r8 --preflight --json
python .scratch/spikes/round8/huashu_art/run_adapter_all.py
python .scratch/spikes/round8/huashu_art/run_qa.py
python .scratch/spikes/round8/huashu_art/assemble_and_eval.py
# D：Huashu Motion
CONTENTOPS_HUASHU_MOTION_RUNTIME=D:/Toolchains/huashu-motion/0.3.1 python scripts/huashu_motion_backend.py projects/e2e-huashu-motion-r8 \
  --film motion/huashu-motion/fifo-film-v2 --asset-id huashu-motion-r8 --placement-id R8-01 \
  --account-id x-superplay-future-intelligence --expected-duration 6.0
node D:/Toolchains/huashu-motion/0.3.1/cli/om.js qa projects/e2e-huashu-motion-r8/assets/generated/huashu-motion/huashu-motion-r8.mp4
# E：Easel
python .scratch/spikes/round8/easel/e8_easel.py ass workbench mix
# F：Manim
python scripts/manim_render.py projects/e2e-p3-manim --preflight --json
# G：1024 模拟录屏
python .scratch/spikes/round8/build_g.py
python scripts/qc_video.py projects/e2e-1024-simulated-recording-r8 --video simulated-recording-1024-r8.mp4
# I：交付
python .scratch/spikes/round8/build_final.py
```

---

## 12. 再触发复核（Round 8 提示词在 head 复跑，2027-01-01）

- **触发情况**：Orca 自动化于 2027-01-01 再次以「Round 8 · 用户全量授权后的收尾与最终交付」触发本分支。Round 8 的 A–I 已在 `9296c565`（2026-12-31）交付、`40751ab6` 修正 0.10.75 依赖锁，其后 Round 9–15 推进到 `bdba92db`（Draft PR #559，三项 CI 绿）。**本次不重做安装、升级、建项目**，只做当前 head 的复核（补上可复跑的实测证据）并把最终交付目录刷新到 Round 14/15 的状态。复核开始时 head 为 `bdba92db`；同一时段还有多个历史轮次提示词被 Orca 同时复跑（Round 1/2/5/11/13 等会话在向本分支追加 docs 提交），因此本文落笔时 head 已前移。本会话只改本报告、[FINAL-DELIVERY](2026-12-31-FINAL-DELIVERY.md)、`projects/e2e-remotion-three` 的 clip 登记（3 个 receipt + 2 个 assets.json）与库外交付目录，未改其它轮次文件。
- **代码基线**：`git diff 9296c565..HEAD -- scripts/animation_render.py src/contentops/media/animation_backend.py extensions/animation-remotion` 为空 → Round 8 的 clip 契约代码此后未改；两账号 DNA 改过（见 §12.1 A）。

### 12.1 A–H 当前 head 复核

| 项 | 复核命令 / 证据 | 结果 |
|---|---|---|
| **A Remotion clip 契约** | `python scripts/animation_render.py projects/e2e-remotion-three --render --spec motion/r8-fi-<title\|cmp\|rag>.json --placement-id R8-<X> --asset-id r8-fi-<x> --account x-superplay-future-intelligence --purpose test --json`（3 次实渲） | **3/3 `EXECUTED`**（title 37.9 s、cmp 44.9 s、rag 47.7 s）。`r8-fi-cmp` SHA `4ca9d1a0…` 与 `r8-fi-rag` SHA `97861dd0…` **与 Round 8 逐字节相同**；`r8-fi-title` SHA `decd861a…` → **`e4c1226c…`**。三条 fingerprint 都变（`31debf98…`→`efabf44c…`、`e4cb1ee7…`→`62064308…`、`4398f56e…`→`62dfef2a…`），因为 fingerprint 含 DNA 摘要而 FI DNA 在 Round 9–15 改过（`highlight_rendering`、`safe_zone`、移除 `visual.motion` 白名单）。标题卡输出变化的直接原因：`animation_backend.hook_visual_contract(dna)` 从 DNA `visual.caption_style.safe_zone` 取 `margin_v_px`（120→480）与 `side_margin_ratio`（0.07→0.1667），`plan_clip` 把它作为 `hook_contract` 注入 `title_card` props，`TitleCard.tsx` 按 `visualContract` 排版。1.5 s 帧对照：红字 headline bbox x 79–795 → **183–755**（左侧内缩到 ≈180 px 安全边距），kicker / headline / 横线 / stakes 四行同步重排（行带 y 774–831、864–975、990–1025、1079–1149）；360px 并排目检仍可读、无截断。`comparison` / `rag_flow` 不读该契约 → 输出字节不变。**结论：clip 契约在 head 仍 PASS；title 输出随 DNA 安全区变化属预期，不是回归**。复核登记已提交（3 个 receipt + `script/assets.json`、`sources/assets.json` 的 title sha）；交付目录里的 Round 8 clip 快照保留原字节（§12.2）。**失败记录**：首次 title 与 rag 前两次共 3 次 `BLOCKED / RENDER_FAILED`（`Timed out after 30000ms while setting up the headless browser`、`Timed out after 25000 ms while trying to connect to the browser`），当时主机有 48–136 个 `chrome.exe` 与约 80 个 node/python 进程（并行复跑的浏览器渲染）；原样重试即通过，未改代码、未换浏览器。 |
| **B HyperFrames 0.10.75 media-use 锁** | `python scripts/media_use_runtime.py verify --lock D:/Toolchains/hyperframes/runtime-lock-0.10.75.json`；`python tests/test_media_use_adapter.py` | `ok true`、`state TRUSTED_RUNTIME`、`file_count 5690`、`version 0.10.75`、`mismatched []`/`missing []`；baseline 顶层仍是 **0.8.222** + `offline_media_use_runtimes` 1 项（0.10.75），`runtime/media-use-package-lock-0.10.75.json` SHA `da2b596a…` 未变；`media-use` 套件 **64/64** 通过（含 committed-baseline 双 profile 用例）。 |
| **C Huashu Art Motion 1.3.2** | `python scripts/huashu_motion_adapter.py projects/e2e-huashu-art-motion-r8 --preflight --json`；`runtime/huashu-art-motion.lock.json` | `state READY`、`problems []`、runtime `version 1.3.2`、`skill_md_sha256 0865cc27…`（= 1.3.2 release manifest）；lock 文件 `version 1.3.2` 未变。**整片交付门禁结论不变：PARTIAL（`deliver.py` 红灯）**；本轮未重跑 17 镜渲染与官方 QA，Round 8 证据仍为实。注意：preflight 会重写 `receipts/huashu-motion-preflight.json`（`created_at` 与 `copy_sha256` 会变，后者因 Round 9–15 的 copy gate 代码变化而不同）→ 已还原为已提交版本，未提交。 |
| **D Huashu Motion `om qa`** | `node D:/Toolchains/huashu-motion/0.3.1/cli/om.js qa projects/e2e-huashu-motion-r8/assets/generated/huashu-motion/huashu-motion-r8.mp4` | 仍 **通过**：`✓ no single-frame pops`、`✓ no stretch of ≥1 s without motion`、`0 hard cut(s)`、`motion per second: 2.1 0.8 0.6 0.6 0.9 0.4 (contrast 0.62)` —— 与 §5 相同。0.6.1 升级仍 `NOT_RUN`（不需要）。 |
| **E Easel workbench overlay** | `python scripts/verify_easel_runtime.py --overlay --generated-profiles --workbench <abs worktree>/.runtime/easel-v030 --json`；`runtime/easel-pins.json` | `status VERIFIED`：`digest_mismatch_count 0`、`overlay_unexpected_count 0`、`digest_undeclared_count 0`、`overlay_present_count 14`、`profile_freshness` 两账号 VERIFIED（DNA 摘要 `d1349aa1…` / `2902bd30…`）、`upstream_tree_blob_count 1073`、expected commit `bb3c8ff0463f…` / tag `v0.3.0` → Round 8 修的 4 个过期摘要仍有效。v0.2.1 回滚树：Round 10 已按用户指令退役并删除（`easel-pins.json` `active v0.3.0`，`engines` 只有 `v0.3.0`）→ 维持 **NOT_RUN / 已退役**。作者 ASS、`--workbench-runtime` 渲染、BGM/SFX 混音管线是 Round 8 的实渲结论，本轮未重渲。 |
| **F 环境归位** | `D:/AgentGovernance/config/policy.json`、`layout.json`；`python scripts/manim_render.py projects/e2e-p3-manim --preflight --json` | policy `1.6.3` 的 `allowedRoots` 为 9 根且含 `D:\Toolchains`；layout `1.2.0`；Manim 不设 `CONTENTOPS_MANIM_PYTHON` → `READY`、`backend manim`、`version 0.22.1`；`runtime/manim.lock.json` `venv_path D:/Toolchains/manim/0.22.1`。 |
| **G 1024 模拟录屏** | 读 `projects/e2e-1024-simulated-recording-r8/receipts/{real-source-duration-simulated,qc-report-simulated-recording-1024-r8}.json` 与成片 SHA | 成片 `final/simulated-recording-1024-r8.mp4` SHA `0689faf7…` = qc 回执 `graded_video_sha256`；`real-source-duration-simulated.json`：诚实口径 `FAIL`、`real_source_duration_ratio 0.0`（real 0.0 s / output 46.067 s / 需 32.247 s / min 0.7），假想口径 `1.0`（仅演示，标注不得当真实）。横幅/资产/claims/capture-plan/storyboard/报告均标注「模拟录屏素材（来自未来智能成片），非真实线上操作录屏」。**更正见下**。 |
| **H BGM/SFX 库（#437）** | `python scripts/bgm_library.py status` | `NO_USABLE_TRACK (0/5 usable)`，5 首仍 `MISSING_FILE`（库根目录与 rights 记录缺失）→ **NOT_RUN**（与 §9 相同；E3 混音管线证据仍只来自合成测试音）。 |

**更正（§8 对 `qc_video` 的描述）**：§8 原写「仅 `real_source_ratio` 与 `real_source_duration_ratio` 未过，其余检查 PASS」，与已提交回执 `projects/e2e-1024-simulated-recording-r8/receipts/qc-report-simulated-recording-1024-r8.{json,md}` 不符。回执实录：overall **FAIL**，**FAIL 级 3 项** —— `script_exists`（缺 `script/master.md`）、`real_source_duration_ratio`（0.0 < 0.70）、`subtitle_burned_or_track`（`subtitle_unverified`：无解码字幕轨或当期烧录证据登记）；**WARN 4 项** —— `caption_srt_present`、`real_source_ratio`、`engine_recorded`（`unrecorded`）、`real_evidence_present`（0）；**INFO 1 项** —— `narration_intelligibility`（`NEEDS_HUMAN`，缺 M5 旁白回执）；其余（`file_size`、`ffprobe_parse`、`video_timeline_coverage`、`resolution`、`aspect_ratio_9_16`、`duration_range`、`video_codec_h264`、`color_metadata`、`audio_present`、`audio_codec_aac`、`rhythm_active_frame_ratio`、`rhythm_static_hold`、`rhythm_pause_uniformity`、`rhythm_total_silence`、`project_yaml`、`source_refs_recorded`、`storyboard_exists`、`source_provenance_complete`、`voice_not_silence`、`voice_quality_declared`）PASS。结论不变（模拟素材不计真实比例，`real_source_duration_ratio` 仍是主阻断），但这条模拟链的红灯面比 §8 写的更大：没有 `script/master.md`，也没有字幕烧录/字幕轨的证据登记。未改回执、未重跑。

### 12.2 最终交付目录刷新（`<OUTPUT_ROOT>/2026-12-31/final/`）

Round 8 的 `manifest.json` 只覆盖 Round 8/9 快照（107 个文件）；Round 14/15 的成片此前只在 `round14/`、`round15/safezone/`。本次补进 `final/`（已有文件字节不变，只新增路径并 upsert manifest）：

- `final/round14/`：`e2e-fi-fifo-minimax-r14.mp4`（SHA `b33226fb…`，Round 14 MiniMax 订阅旁白端到端成片）+ `receipts/`（`produce-video.json`、`qc-report-e2e-fi-fifo-minimax-r14.json|.md`、`narration.json`、`minimax-speech.json`、`m5-run.json`、`compose.json`）。
- `final/round15/safezone/`：双账号安全区重渲成片 `fi-safezone-hyperframes-0.10.75-2026-12-31.mp4`（`b396b4a1…`）、`1024-safezone-hyperframes-0.10.75-2026-12-31.mp4`（`24a7b641…`）及 pure-render/compose 回执、`*-safezone-video-eval.json`、`*-safezone-pixel-check.json`、360px 联系表与抽帧、两份 safezone shot spec（共 16 个文件；临时 `.concat.txt` 未收）。
- `final/docs/`：新增 Round 11/12/13/14 报告、`cleanup-final`、`video-pipeline-research-notes`、Codex 最终审阅与全引擎评估；刷新 Round 8 报告、FINAL-DELIVERY 与 Round 15 验收报告的副本（`cleanup-final` 拷贝时与并行会话的已提交版本一致）。
- `manifest.json`：新增 `reverified_on: 2027-01-01` 与 `reverify_note`，条目 107 → 139（新增 32、更新 3），逐个校验 SHA-256 / bytes 全部一致。

**候选口径不变**：`candidates/` 仍是 Round 3 六条（对拍基线，`fi-best-hyperframes-0.10.75.mp4`、`1024-best-hyperframes-0.10.75.mp4`）；Round 15 的安全区重渲成片在 `round15/safezone/`，是当前主链的最新成片（活跃比 0.377 / 0.367 vs Round 3 HF 的 0.502 / 0.459，是否采用待用户判断，见 §6 与 Round 15 §2.D）。

### 12.3 本次复跑的改动与边界

- **提交**：本报告 §12、`FINAL-DELIVERY.md` 的 §3/§6 增补、`projects/e2e-remotion-three` 的 3 个 receipt + `script/assets.json` + `sources/assets.json`（title clip 新 SHA / 三条新 fingerprint 登记）；交付目录在库外（本机 `D:/AI-Outputs`），不入库。
- **边界**：未重做安装/升级/建项目/升级版本锁；未调用付费 provider；未合并 main（PR #559 仍 Draft）；未自动批准 human review；未发布；未改 `.runtime/easel-v030/`；未提交本地私有文件或主机绝对路径素材。
- **本轮只跑的新实测**：3 条 Remotion clip 重渲、`tests/test_media_use_adapter.py`（64/64）、`media_use_runtime.py verify`、Huashu Art Motion preflight、`om qa`、Easel overlay verify、Manim preflight、`bgm_library.py status` 与若干只读文件核对。其余 Round 8 证据（17 镜 Huashu 渲染/QA/deliver 门禁、Easel 三例、1024 成片）沿用 `9296c565` 的记录，本轮未重跑。
