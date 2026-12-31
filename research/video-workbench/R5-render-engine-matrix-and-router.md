---
status: experiment
canonical: false
issue: "#251"
date: 2026-12-31
---

# R5 渲染与合成引擎矩阵（Remotion / HyperFrames / Easel 等）与统一引擎契约设计

> 调研日期：2026-12-31 · 角色：只读专项子代理 R5 · 工作目录：`video-line-rework`（分支 `research/video-line-workbench`）
> 方法：仅 `Read` / `Grep` / `Glob` / `WebFetch`；未写任何文件、未执行任何命令。仓库证据给 `file:line`；公开事实当日通过 GitHub API / raw / npm registry / 官方文档核实；本机 skills 与 `.hyperframes` 仅只读查看。
> 标 `UNVERIFIED` / `NOT_INSTALLED_OR_UNVERIFIED` 的地方是本机确实查不到，不做推断。

---

## 0. 一页结论（先给 Founder）

1. **线路混乱不是“引擎太差”，是“三个不同层级的东西被当成同一层互换”。** Easel `assemble.py` 是**整集时间轴合成器（L2）**；Remotion / HyperFrames / Huashu / Manim / Motion Canvas 在本仓的真实定位都是**镜头子片渲染器（L1）**——它们甚至各自只产出 2–8 秒静音片段（`src/contentops/media/motion_sample.py:27-28`）。把它们当“三个可互换的整片引擎”由 agent 随手挑，是失败的第一根因。
2. **仓库其实已经写对了骨架，但只锁住了“一条路”。** `motion_backend.py` 已实现“preflight 一次决议 + 输入 digest 绑定 + 过期即 BLOCKED”（`src/contentops/workflow/motion_backend.py:115-257`），`m5_preflight.py` 已把决议写进 `receipts/m5-preflight.json`（`src/contentops/workflow/m5_preflight.py:146-164`）——但它只覆盖 M5 的 motion 阶段；**绕过 M5 / 直接用 coding agent 宿主 skill 跑 `npx hyperframes render` 或 `npx remotion render` 的路径，完全不在这个锁里**。
3. **本机存在 4 个“诱惑源”**：`~/.agents/skills/hyperframes`、`~/.codebuddy/skills/hyperframes-*`（教 agent 跑 `npx hyperframes render --quality looks -o out.mp4`）、`~/.agents/skills/remotion-render`（教 agent 跑 `npx remotion render ...`）、`~/.agents/skills/huashu-art-motion`（教 agent `python render.py --spec ... --out 镜NN.mp4` 再 `ffmpeg concat`）。它们都没有“先过 ContentOps 的 rights/claim/QC/回执门”的概念。
4. **HyperFrames 现在有三条版本线同时在仓内出现**：`0.8.33`（`motion_handoff.py:35-39` 的 MotionClone 外部握手）、`0.8.222`（`runtime/media-use-runtime-baseline.json:3-14` 与 `hyperframes_import.py:34`）、`0.10.46`（`runtime/skill-registry.json:10-22` 与 `docs/MOTION-AUTHORING-HYPERFRAMES.md:4`）；npm 当日 latest 是 `0.10.84`。Remotion 侧锁在 `4.0.551`（`runtime/remotion.lock.json:3-8`），npm 当日 latest 是 `4.0.553`（2026-12-30 发布）。
5. **许可事实修正/确认**：`@remotion/player` **不是 MIT**——一手证据：`packages/player/package.json` 的 `license` 字段是 `"SEE LICENSE IN LICENSE.md"`，npm registry `@remotion/player@4.0.553` 同字段；`packages/player/` 目录下没有自己的 LICENSE 文件；仓库根与 `packages/core/LICENSE.md` 是**两档 Remotion License（Free License + Company License）**。HyperFrames 是 **Apache-2.0**（`heygen-com/hyperframes`，根 LICENSE 为 Apache 2.0，`Copyright 2026 HeyGen, Inc.`），官方页面写明 “Apache 2.0 license, with no per-render fees or commercial-use thresholds”。
6. **建议的收敛**：Easel 保持唯一 L2 合成器；L1 只保留 3 个被 pin 的 backend（`remotion` / `huashu-art-motion` / 实验性 `manim`），`huashu-motion`、`motion-canvas` 冻结，`render_film.py` 仅预览；HyperFrames 继续“只导入不渲染”直到单独决策；新增 **Timeline IR + render-plan 决议 + 反绕过检查**（详见 §C.3–C.5）。

---

## A. 现状取证：仓库与本机的“多引擎各自为政”

### A.1 能触发“视频/子片渲染”的全部入口（按产物粒度）

| 入口 | 真实层级 | 输入契约 | 产物粒度 | 自动 QC | 权利/人审 | 失败表现 |
|---|---|---|---|---|---|---|
| `scripts/assemble_easel.py` | **L2 整集合成器** | `script/storyboard.json`（经 `run()`），上游 `auto-short-video/scripts/assemble.py` | 整集 MP4 | 否（由 M5 后续 `qc_video.py`/`qc_visual.py` 接） | M5 compose 阶段校验 attempt 身份与 `storyboard_sha256`/`output_sha256` | `RuntimeError("Easel runtime not usable…")`（`assemble_easel.py:75-80`） |
| `src/contentops/workflow/m5_compose_stage.py:24-101` | L2 的 M5 门面 | `compose()` 回调 + storyboard | 写 `receipts/compose.json` | 仅做身份校验；不通过则 `M5_COMPOSE_ATTEMPT_IDENTITY_REQUIRED`（`:41-64`） | 强制 4 个 SHA-256 与 `PROMOTED` 状态（`:45-59`） | `blocked_error(f"compose: {reason}")`（`:99-100`） |
| `scripts/animation_render.py` | **L1 Remotion 镜头子片** | spec JSON：`template`/`props`/`duration_s`/`backend`/`shot_type`/`input_kind`/`source_in_seconds`（`:799-910`） | `assets/generated/remotion/<asset>.mp4`，2–8 s **静音** | 是，`check_motion_sample`（`:1017-1025`） | `recording_mark` 必须 intake 可信录屏（`:821-849`）；1024 生产必须真实录屏 | 退出 1 且 stdout 单行 JSON `BLOCKED`，**不替换**其它引擎（`:1-7` 文档串） |
| `scripts/manim_render.py` | L1 Manim 子片（仅数学/注意力） | spec + `definition_source{source_ref_id, sha256}`（`animation_backend.py:498-529`） | `assets/generated/manim/<asset>.mp4` | 是（`:630-635`） | 必须绑定可信定义源 | 退出 1 `BLOCKED`（`:693-728`） |
| `scripts/huashu_motion_adapter.py` + `scripts/huashu_render.py` | L1 Huashu Art Motion 子片 | spec（huashu 参数化片段/整片） | `assets/generated/huashu/…` | 是（adapter 内 `check_motion_sample`） | `copy_review`、`x-superplay-huashu-motion` skill 绑定（`:45-52`） | `huashu_render.py` 对 favicon 404 做 204 补丁后再跑上游 `scripts/engine/render.py`（`:65-85`），其它错误保持失败 |
| `scripts/huashu_motion_backend.py` | L1 第二套 Huashu（`huashu-motion`） | 项目内 HTML film + `--expected-duration` | 单个 M5 视觉资产 | 是 | 依赖 `runtime/huashu-motion.lock.json` | `BackendError`（`:32-33`） |
| `scripts/motion_canvas_adapter.py` | L1 但**无 headless CLI** | `--preflight`/`--prepare`/`--import-editor-export` | 只接受人类从编辑器导出的 MP4 | 导入时 `check_motion_sample` | 登记走共享链 | `EDITOR_EXPORT_REQUIRED`（`:1-17`；`animation_backend.py:908-914`） |
| `scripts/render_film.py` | **预览，不是成片** | `om still` 抽出的 `index-<t>s.png` | animatic MP4 | 否 | 无 | 退出 2；明说 “not a frame-accurate final render”（`:1-24`, `:92-95`） |
| `scripts/build_motion_film.py` | 旧编排链 | 旁白 → 节拍 → 片段 → 合成 → QC | 一条样片 | 调 `qc_video.py` | 写 `receipts/motion-build.json` | 失败指出步骤与文件（`:18-29`） |
| `scripts/build_code_animation_sample.py` | 旧编排链的合成 | 外部 skill 片段 + `motion/timeline.json` | 样片 | `qc_video` | 生成占比 ≥10% 拒绝（`:41-43`） | 通过 `assemble_easel.run` 合成（`:524-525`） |
| `scripts/produce_video.py` | 诊断入口 | `--project/--account/--topic` | 复用 M5 | — | 文档串明说“稳定入口是 `scripts/make_content.py run`”，直接调用不保证 6 道门（`:12-16`） | — |
| `src/contentops/media/hyperframes_import.py` | **只导入** HyperFrames 产物，不执行 HTML | spec：`motion/composition/*`（HTML/JS/CSS/fonts）、锁定 `runtime_version=="0.8.222"`、`export` mp4 | 注册为 GENERATED_VIDEO | 导入时 `check_motion_sample` + `ffprobe` + 解码（`:242-250`） | composition 文件级 `SELF_AUTHORED`/`LICENSED_DEPENDENCY` 白名单（`:195-208`）；1024 仍需真实录屏（`:286-289`） | `HYPERFRAMES_*` 异常码（`:41-43`） |
| `src/contentops/media/motion_handoff.py` | 外部握手契约（MotionClone 2.0.0 / HyperFrames 0.8.33） | handoff JSON | **无 CLI，无渲染**（`docs/MOTION-WORKFLOW-SPEC.md:111-113`） | 无 | 仅 `ACCEPTED_FOR_REVIEW`，不入 manifest | `HandoffError`（`:51-63`） |

**要点**：除 `assemble_easel.py` / `m5_compose_stage.py` / `build_code_animation_sample.py` 外，**所有 L1 入口的产物都只是“一个镜头的一小段静音视频”**，没有任何一个能单独出整集；而且它们各自只做 `check_motion_sample`（2–8 s/静音/1080×1920/H.264/yuv420p/帧时间戳 CFR 30，`motion_sample.py:101-156`），**不会**自动跑整集 `qc_video.py` / `qc_visual.py`。

### A.2 入口是如何被“统一调度”的（已存在的锁）

- `src/contentops/workflow/m5_motion_stage.py:644-669` 是三选一分派：
  - `CLIP_BACKENDS`（remotion/motion-canvas/manim）→ `scripts/animation_render.py`
  - `huashu-motion` → `scripts/huashu_motion_backend.py`
  - 其它 → `scripts/huashu_motion_adapter.py`
- 失败即 `blocked_error(f"{shot_backend} blocked for {placement_id}: …")`（`:689-693`）。
- 强刷（`--force-render`）要求 `execution.state == "EXECUTED"` 且 `reused is False`，并重新校验产物字节与回执 SHA（`:694-701`），同时用 `restore_clip_files_on_error` 做**原子候选替换**（`:670-681`）——这正是“原子候选替换 + SHA-256 绑定”的现有先例。
- `m5_motion_stage.py:410-414`：clip backend **必须**有显式 `motion.shot_plan`，不许用 Huashu 自动计划冒充。
- `m5_motion_stage.py:224-230`：`huashu-motion` 在 `_validate_retained_motion_plan` 里被显式跳过时长校验（注释：“uses the actual slot as its required-duration runtime contract”），超出 `CLIP_BACKENDS | {huashu-art-motion}` 的其它 backend 也直接 `continue`——这是现有校验的一处“缺口”。

### A.3 `remotion` / `hyperframes` 在仓库内命中的分类

**`src/` 命中 5 个文件（全部是真实接线或契约，不是文档）**
- `src/contentops/workflow/m5_motion_stage.py:40,616` — 强制重渲路径与允许强刷的 backend 列表（remotion/huashu-motion/huashu-art-motion）。
- `src/contentops/media/animation_backend.py:34,71-104,1130-1291` — backend 常量、模板表、镜头类型兼容表、能力矩阵（remotion / remotion-three / huashu-art-motion / huashu-motion / manim / motion-canvas；默认状态全部 `IMPLEMENTED_NOT_VERIFIED`）。
- `src/contentops/media/media_use_adapter.py:1,133,156,206,1112,1615-1616` — HyperFrames `media-use` 适配器（**资产操作**，不是渲染）。
- `src/contentops/media/hyperframes_import.py` — 上面已述（导入）。
- `src/contentops/media/motion_handoff.py:38` — `hyperframes_version: "0.8.33"`。

**`scripts/` 命中 6 个文件**
- 真实接线：`scripts/animation_render.py`（remotion CLI `node …/remotion-cli.js render`，`:989-1002`）、`scripts/manim_render.py`（`python -m manim render`，`:605-611`）、`scripts/media_use_runtime.py` / `scripts/media_use_adapter.py`（HyperFrames 资产运行时）。
- 策略检查：`scripts/check_repo_secrets.py:190`（`tests/test_hyperframes_import.py` 的已知合成凭据白名单）、`scripts/check_repo_policy.py:119,171-188`（`.hyperframes` 被列为 `LOCAL_STATE_DIRS`，禁止被 git 跟踪）。

**`config/` 命中 5 个文件**
- `config/accounts/x-superplay-1024.json:130-131` — 账号 DNA 的 `motion_profile.backend = "huashu-art-motion"`；`:403-407` — `shot_vocabulary` 步骤注明 “re-express in HyperFrames, never run its Remotion assets”（**注意：这是“用 HyperFrames 表达镜头词汇”的表述，与当前 HyperFrames“只导入”的政策存在语义张力**）。
- `config/accounts/x-superplay-future-intelligence.json`、`config/governance/branch-registry.json`、`config/docs/doc-freshness.json`、`config/ci/test-suites.json` — 仅登记/清单。

**`skills/` 与 `extensions/`**
- `extensions/animation-remotion/SKILL.md:20`：“Render through `scripts/animation_render.py`. Easel remains the episode compositor.”
- `extensions/animation-remotion/package.json:11-16` 固定 `@remotion/cli` / `remotion` / `@remotion/three` = `4.0.551`；有 `src/*.tsx` 7 个文件（AnnotationCard / RagFlow / RecordingMark / Technical3DExplainer / TitleCard / flowTiming / index）。
- `extensions/motion-canvas/` 只有 `package.json` / `package-lock.json` / `vite.config.ts` / `tsconfig.json`，**没有 `src/`**（模板未随仓提交）。
- **`node_modules` 均未安装**（本 worktree 下 `extensions/animation-remotion/node_modules/@remotion/*/package.json` 无匹配）→ 本 worktree 无法直接跑 Remotion 渲染。

### A.4 本机“诱惑源”：宿主 skills 直接教 agent 跑什么

| 技能（本机只读） | 直接教给 agent 的命令 | 与 ContentOps 门的关系 |
|---|---|---|
| `~/.agents/skills/hyperframes/SKILL.md:6,12,14,52` | `node <SKILLS>/hyperframes/scripts/plugin-cli.mjs <command>`（即 `npx hyperframes …`）：`init` / `check --json` / `snapshot --review` / `preview --background` / `render` | 无。且第 12 行写 “Use it unless another framework or a plain browser recording is asked for” —— **默认推荐使用** |
| `~/.agents/skills/hyperframes-cli/SKILL.md:40` | `npx hyperframes render --quality looks -o out.mp4`（draft/delivery；cloud/lambda/cloudrun） | 无 |
| `~/.agents/skills/hyperframes-cli/SKILL.md:12` | “It needs Node.js 22.19+ and FFmpeg”；`browser ensure`（`:79`） | 无 |
| `~/.agents/skills/hyperframes-core/SKILL.md:8,38-50` | 组合契约：`data-*` 时间属性、`class="clip"`、`window.__timelines["<id>"]`、可寻址时间线、确定性禁令 | 无 |
| `~/.agents/skills/remotion-render/SKILL.md:18,31,45` | `npx remotion render [composition-id] out/video.mp4`、`--props=./props.json`、`--license-key=…` | 无；且教 agent 自行处理 license key |
| `~/.agents/skills/remotion-create/SKILL.md:23,32` | `npx create-video@latest --yes --blank --no-tailwind .` —— 会在任意目录 **scaffold 一个新 Remotion 工程并装依赖** | 无；与仓库 FILE-PLACEMENT-POLICY 冲突 |
| `~/.agents/skills/remotion-studio/SKILL.md:12,18` | `npx remotion studio` / `--no-open` | 无 |
| `~/.agents/skills/remotion-license/SKILL.md:9,19,42-45` | “Remotion 对个人与 ≤3 人组织免费”；可走 Remotion MCP 直接**购买** license | 无；存在意外付费动作面 |
| `~/.agents/skills/huashu-art-motion/SKILL.md:17-30` | 写 `镜头表.md` → `storyboard_lint.py` → `cp -R <skill>/scripts/engine <项目>/代码工程` → `uv run --with playwright python render.py --spec 镜NN.json --out 镜NN.mp4` → `ffmpeg -f concat …成片.mp4` → `qa.py` → `deliver.py` | 无；且它自己的 `deliver.py` 自成一套交付门 |
| `~/.agents/skills/video-shotcraft/SKILL.md:3,8-11` | 104 张镜头配方卡 + Remotion 模板；描述写 “Remotion + 真实页面截图 + 2.5D 运镜” | 无 |

**这正是 Founder 说的“不同 coding agent 调不同引擎”的机制来源**：三个宿主（Claude Code / CodeBuddy / Codex）加载的是同一批宿主 skills，它们**不知道** `motion_backend`、`preflight`、`check_motion_sample`、`ClaimLedger`、`rights_gate` 的存在。

同时，仓库自己在 `AGENTS.md:45` 允许 agent 通过 `skill_route.py --authoring` 读两份“创作参考”（`docs/MOTION-AUTHORING-HYPERFRAMES.md` / `docs/MOTION-AUTHORING-REMOTION.md`）。这条路径**只读文件、不探测宿主**（`scripts/skill_route.py:846-883`：校验 `Contract:`/`Reference:` 行与 ≥3 条 bullet，返回 `execution_authorized: false`），本身是安全的；问题在于它**没有告诉 agent “读完不要直接去跑 npx”**。

### A.5 版本 / 路径解析现状（一张表）

| 引擎 | 仓内 pin | 解析方式 | 本机状态 |
|---|---|---|---|
| Easel | `v0.3.0` / `bb3c8ff0463f36c202454d74171682ba6e470cb1` / tree `c26fc96a…`（`runtime/easel-pins.json:27-47`）；v0.2.1 为 rollback（`:7-25`）；FROZEN（`:3`） | `scripts/resolve_easel.py`（`assemble_easel.py:74-80`，`live=False`）；v0.3 workbench 走 `resolve_easel_workbench`（`:63-72`） | 本 worktree 无 `.runtime/`（Glob 空）；只读副本在 `Video-550-round-2/.runtime/easel-v030/`（本报告已读其 `skills/builtin/auto-short-video/`） |
| Remotion | `4.0.551`（`runtime/remotion.lock.json:3-8`），lock 备注写明 license 为自定义、SPDX `NOASSERTION`（`:11`） | `REMOTION_ROOT=extensions/animation-remotion`，CLI=`node_modules/@remotion/cli/remotion-cli.js`（`animation_render.py:44-45`）；preflight 校验 node/ffmpeg/browser/node_modules 与 CLI/core 版本严格等于 4.0.551（`animation_backend.py:884-905`） | worktree 无 `node_modules` → `NOT_INSTALLED`（该 worktree） |
| HyperFrames | **三条线**：0.8.33（`motion_handoff.py:35-39`）/ 0.8.222（`runtime/media-use-runtime-baseline.json:3-14`，含 SRI、tree sha、`approval.approved 2026-10-31` 限定“离线资产操作”）/ 0.10.46（`runtime/skill-registry.json:10-22`，仅“创作指引参考”） | `hyperframes_import.py:179-184` 要求 baseline 版本严格等于 spec 的 `runtime_version`；`media_use_adapter.py:133` 指向 `https://github.com/heygen-com/hyperframes` | worktree 无 `.runtime/hyperframes*` → `NOT_INSTALLED_OR_UNVERIFIED`；**宿主有**：`~/.hyperframes/install-state.json`（marker `2026-08-04`）+ `~/.hyperframes/cache/` 482 个 registry 缓存 JSON → 说明宿主机曾运行过 HyperFrames CLI；`~/.agents/skills/hyperframes/scripts/plugin-cli.mjs` 存在 |
| Manim | `0.22.1`，隔离 venv（`runtime/manim.lock.json:3-13`，`venv_path` 是 `D:/AI-Outputs/...` 绝对路径，`:10`） | `scripts/manim_render.py:118-135` 读 lock，`_venv_python` 不回退系统解释器 | 未探测；`NOT_INSTALLED_OR_UNVERIFIED` |
| Motion Canvas | `3.17.2`，`EDITOR_EXPORT_REQUIRED`（`runtime/motion-canvas.lock.json:5-23`） | `scripts/motion_canvas_adapter.py` | `NOT_INSTALLED_OR_UNVERIFIED` |
| Huashu Art Motion | 上游 `1.2.0`（adapter 常量，`huashu_motion_adapter.py:48`），宿主 skills 同 `~/.agents/skills/huashu-art-motion/SKILL.md:8` 声明 `1.3.2` | `contentops.media.huashu_runtime.find_runtime`；preflight 要求 `SKILL.md` 有 `version:` 且存在 `scripts/film_gate.py`（`m5_preflight.py:91-100`） | 宿主有 skill 目录；preflight 未实跑 |
| Huashu Motion | `0.3.1` / commit `52467f9…` / `.runtime/huashu-motion`（`runtime/huashu-motion.lock.json:3-8`） | `scripts/huashu_motion_backend.py` | worktree 无 `.runtime/` → `NOT_INSTALLED_OR_UNVERIFIED` |

### A.6 本机安装状态（只读核对结论）

- HyperFrames CLI：**宿主曾用**（`~/.hyperframes` marker 2026-08-04 + 482 个 registry 缓存；`plugin-cli.mjs` 在共享 store）。但仓库口径的 **0.8.222 受信任 lock 运行时在本 worktree 不存在** → `NOT_INSTALLED_OR_UNVERIFIED`。
- Remotion：本 worktree 无 `node_modules`；宿主是否在其它目录装过未查、不推断 → `NOT_INSTALLED_OR_UNVERIFIED`。
- Chrome headless shell：未查（Glob 未覆盖 `~/.cache/puppeteer` 等；`animation_render.py:121-135` 的 `_browser()` 会先找 `CONTENTOPS_REMOTION_BROWSER`，再找系统 Chrome/Edge）。
- Easel：本 worktree 无 `.runtime/`；只读副本在 `Video-550-round-2/.runtime/easel-v030/`。

### A.7 现状问题归纳（为什么“都不是完整链路”）

1. **层级错配**（最致命）：宿主 skills 把 HyperFrames / Remotion 描述成“做整支片子”的框架；仓库实际用它们做 **2–8 秒、静音、单镜** 的“视觉支持”（`animation_backend.py:1-11` 的模块文档已写明 “A clip backend renders one short silent MP4. It does not compose the episode”）。agent 按 skill 文档做整片 → 自然缺旁白/字幕/BGM/QC/回执。
2. **两套交付语言**：仓库是 `TECHNICALLY_CHECKED + PENDING_FOUNDER_REVIEW + production_ready:false`；宿主 skills 是 “render → 交付说明/REVIEW.md → feedback --rating”。agent 极易把“渲染成功”当成“可交付”。
3. **同一引擎多条版本线**（HyperFrames 三条），且 `hyperframes_import.py` 只认 0.8.222；agent 一跑 `npx hyperframes render` 就会得到 0.10.x 产物，与导入器版本校验直接冲突（`hyperframes_import.py:179-184` `SCHEMA_OR_VERSION`）。
4. **`motion_backend` 只锁 M5**：preflight 决议只管 M5 的 motion 阶段；`scripts/animation_render.py`、`scripts/manim_render.py`、`scripts/huashu_motion_adapter.py` 都是**可直接被 agent 单独调用**的 CLI（有完整参数与 `--json`），并不要求先有 `receipts/m5-preflight.json`。
5. **验证缺口**：`m5_motion_stage.py:224-230` 对 `huashu-motion` 跳过时长校验；`CAPABILITY_DEFAULT_STATE` 全部 `IMPLEMENTED_NOT_VERIFIED`（`animation_backend.py:1180-1191`），说明没有任何 backend 有“回执支撑的渲染验证”。
6. **l icense 风险面**：`remotion-license` skill 指导 agent 走 MCP 购买；`video-shotcraft` 描述为 “Remotion …” 资产；`config/accounts/x-superplay-1024.json:407` 又写“never run its Remotion assets”——**规则互相打架**，agent 只能猜。

---

## B. 三大主角引擎的官方真实能力边界（核实日 2026-12-31）

### B.1 Easel v0.3.0（本地只读源码 `Video-550-round-2/.runtime/easel-v030/`）

**输入分镜 schema（上游 `skills/builtin/auto-short-video/scripts/assemble.py:8-21`）**

```jsonc
{
  "size": "1080x1920",            // 可选，默认 1080x1920
  "image_motion": "ken-burns",    // 可选；static 为完全静止
  "shots": [
    {"image": "shot1.png", "duration": 3.0, "caption": "第一句话", "motion": "static"},
    {"video": "clip2.mp4", "caption": "第二句"}   // image 或 video 二选一
  ],
  "narration": "voice.mp3",       // 可选，总时长跟随它
  "bgm": "bgm.mp3",               // 可选，自动压低混音
  "subtitle": "sub.srt",          // 可选，烧录；没给则按 caption 自动生成
  "bgm_volume": 0.25
}
```

**逐字段核实（读代码）**
- 每镜 **只有**：`image` 或 `video` 二选一、`duration`、`caption`、`motion`（`static` / `ken-burns` 两种，`assemble.py:201-210` 硬编码 `scale+pad` 或 `zoompan z='min(zoom+0.0008,1.08)'`），另有 `audio_mode == "native"` 可保留源音（`:330-336`）。
- 全局：`narration`、`bgm`、`bgm_volume`、`subtitle`、`image_motion`、`pad_mode`（`trim|auto|stretch|loop|freeze`，`:198-278`）、`sfx` 列表（`file`/`at`/`volume`，`:374-425`）。
- **没有**：镜头级转场、关键帧时间轴、画中画（只有整镜全幅）、逐字字幕动效、调色/滤镜、每镜独立音频轨、多层叠加。`image_motion` 只有两种；`zoompan` 参数是写死的。
- 音频链：`narration` + `bgm` + `sfx` → `amix`，`bgm` 有 `sidechaincompress` ducking（`:396-420`）。
- 字幕：若无 `subtitle` 则由 `caption` 自动生成 SRT → 转 ASS → `subtitles=` 烧录（`:449`；本仓 Windows 盘中路径 bug 的 workaround 见 `scripts/assemble_easel.py:1-28,83-86`）。

**结论：它是“固定槽位拼装器”，不是灵活剪辑器。** 它已接好的部分是真正的生产资产：**TTS 后可比的旁白时长均分、BGM 自动 ducking、caption→SRT→ASS 样式烧录、ffmpeg concat、确定性输出**。硬伤也明确：
- 每镜只有“一张图缓慢推近”（`zoompan` 固定 1.08 上限）或硬切，**没有镜头间运动设计、没有叠加层、没有节奏变化** → 这就是用户体感“翻页感 / PPT 感”的代码根因（与 `huashu-art-motion/SKILL.md:64` 自己列的“翻页式 PPT”是同一类病症）。
- 时间轴以“镜”为最小单位，无法表达“镜内第 1.2 秒出现标注”。
- 因此它**擅长 L2（把已做好的镜头+音频+字幕可靠合成为母版），不擅长 L1（复杂动效）**。

### B.2 Remotion（`remotion-dev/remotion`，GitHub API + raw + npm，2026-12-31）

- 仓库：`full_name: "remotion-dev/remotion"`，`default_branch: main`，`stargazers_count: 82709`，`pushed_at: 2026-12-31T13:26:53Z`，`archived: false`。**`license.spdx_id: "NOASSERTION"`, `name: "Other"`**（自定义许可，GitHub 不识别为 OSS）。
- 最新 release：`v4.0.553`，`published_at: 2026-12-30T17:12:37Z`。npm `remotion@latest` = `4.0.553`，`license: "SEE LICENSE IN LICENSE.md"`。
- **许可（一手文件 `LICENSE.md` 与 `packages/core/LICENSE.md`）**：两档 **Remotion License**（Free License + Company License）。Free 适用：“an individual” / “a for-profit organization with up to 3 employees” / “a non-profit or not-for-profit organization” / 评估期且未商业使用；其余必须 Company License。授权范围是“to use the software non-commercially or commercially for the purpose of creating videos and images”。**禁止**“selling, renting, licensing, relicensing, or sublicensing your own derivate of Remotion”。许可文本**没有**单独点名 `@remotion/player`。
- **`@remotion/player` 到底是不是 MIT——一手核实结论：不是。**
  - `packages/player/package.json`：`name: "@remotion/player"`，`version: "4.0.553"`，`license: "SEE LICENSE IN LICENSE.md"`；
  - `packages/player/` 目录内容列出来**没有 LICENSE 文件**（`.npmignore`、`README.md`、`bundle.ts`、`src`、…）；
  - `packages/core/` 有 `LICENSE.md`，内容是同两份 Remotion License；
  - npm registry `@remotion/player@4.0.553`：`license: "SEE LICENSE IN LICENSE.md"`。
  - → 之前“player 非 MIT”的结论**成立**；但要精确表述为：“player 的包元数据指向 Remotion License，仓库内未见任何 MIT 授权声明；不能把它当作 MIT 依赖。”
  - 仓内 `runtime/remotion.lock.json:11` 已写对：“Free license covers an individual or a for-profit organization of up to 3 employees creating videos; selling a Remotion derivative is not allowed. SPDX on the GitHub repo object is NOASSERTION because the license is custom.” 建议再补 `@remotion/player` 的这一条。
- 核心机制（官方文档核实）：
  - **Composition** 注册；**`calculateMetadata`** 是 `<Composition>` 上的回调，可 async，返回 `props`/`durationInFrames`/`width`/`height`/`fps`/`defaultCodec` 等；渲染时“runs in a separate tab, as part of the render process calling `selectComposition()`”，“called a single time, independently from the concurrency of the render”。
  - **`<OffthreadVideo>`**：渲染时“extracts the exact frame from the video and displays it in an `<Img>` tag”，抽取“outside the browser using FFmpeg”；`transparent` 时用 PNG（更慢）；不支持 `loop`、不支持倒放、不支持 `@remotion/web-renderer`；`toneFrequency` 预览不可用、`audioStreamIndex` 仅渲染时可用。
  - **`<Audio>` / `<Sequence>` / `<Series>`** 是常用时间与音频组合件（本报告未逐一抓取单页，属官方公开 API 名）。
  - 渲染形态：headless Chrome/Chromium 逐帧截图 + FFmpeg 编码（`remotion-render` skill 明确 “Use Remotion's bundled browser for rendering… Do not reuse a recording browser or set `--browser-executable`…” → 与仓库 `animation_render.py:121-135,999-1000` **主动复用系统浏览器并传 `--browser-executable`** 的做法相反；仓库这样做是为了离线/版本可控，需要在契约里注明）。
  - **`@remotion/player`**：React 组件，“embed Remotion videos in any React app and customize the video content at runtime”；`<Thumbnail>` 嵌静帧。它**不需要渲染**（浏览器内播放），是“工作台实时预览”的天然选型；文档页未提许可条款。
  - **Studio**：`npx remotion studio` 可视化编辑/预览；与 Player 同属“人看”的工具，不是生产入口。
- **为什么它不是完整自媒体链路**：没有选题、调研、claims/证据、权限/版权、文案审稿、配音、字幕样式、整集账面、QC、人审、平台多规格派生。它只解决“给 React 组件 + props，出一段确定性的帧序列/MP4”。
- **它最适合承担**：**L1 镜头/子片渲染器**（数据驱动计数、公式、代码高亮、多版本对比类镜头）+ **可能的 L2 备选**（见 §C.1 的跨界代价）+ **`@remotion/player` 作为工作台浏览器实时预览器**（不渲染、不产出成片，成本最低）。

### B.3 HyperFrames（`heygen-com/hyperframes`，GitHub API + raw + npm + `docs/guides/rendering.mdx`，2026-12-31）

- 仓库：`full_name: "heygen-com/hyperframes"`，`default_branch: main`，`stargazers_count: 117434`，`pushed_at: 2026-12-31T09:15:55Z`，**`license.spdx_id: "Apache-2.0"`**；topics 含 `remotion-alternative`、`agent-skills`、`html-to-video`。根 LICENSE = Apache License 2.0，`Copyright 2026 HeyGen, Inc.`。
- 版本：npm `hyperframes@latest` = **`0.10.84`**，Apache-2.0，`bin: hyperframes → bin/hyperframes.mjs`，`engines.node >= 22.19.0`，19 个运行时依赖（`puppeteer-core`、`@puppeteer/browsers`、`esbuild`、…）+ optional `sharp`。
- 官方定位（README）："Write HTML. Render video. Built for agents."；“The renderer seeks each frame in headless Chrome and encodes the result with FFmpeg”；“the same input produces the same video”。README 明写：**“Apache 2.0 license, with no per-render fees or commercial-use thresholds”**；并自述灵感来自 Remotion（“HTML + CSS + seekable animation” vs “React components”）。
- **Composition 契约（README + 宿主 `hyperframes-core/SKILL.md`）**：
  - 根元素 `data-composition-id` / `data-start` / `data-width` / `data-height`；`data-duration` 决定片长（超出的被剪、提前结束的保持最后一帧）。
  - 计时元素：`class="clip"` + `data-start` + `data-duration`（+ `data-track-index` 仅 Studio 轨道；**绘制顺序是 `z-index`**；不重叠的 clip 可共用一条轨道）。
  - 暂停时间线需注册：`window.__timelines["<data-composition-id>"] = tl`。
  - **确定性禁令**（`hyperframes/SKILL.md:25`）：“No `Date.now()`, unseeded `Math.random()`, network fetches, timers or `repeat: -1`. Everything visible is a function of timeline time.” —— 这就是“wall-clock 动画会丢帧/跳帧”的官方根因：渲染器是**暂停页面后逐帧 seek**，任何依赖真实时钟的动画在 seek 时不会前进，于是出现卡帧/跳帧。
  - 媒体：`<video>` 播声音要 `data-has-audio="true"`，否则 muted；“Never `play()`, `pause()` or seek media”；每个 `<audio>` 必须有 `id` 否则不进混音；不要给媒体加 `crossorigin`；**时间要打在 `<video>` 上而不是 wrapper**；路径用 `assets/...` 相对路径；只有内置字体可按名解析，其它需 `@font-face`。
  - 地面规则：不 tween `display/visibility/autoAlpha`；不要对 GSAP 动的元素用 CSS `transform`；只动 transform 不动 `left/top/width/height`。
- **官方硬限制（`docs/guides/rendering.mdx`，均已核实）**：
  - 单个 composition HTML 文件 **> 16 MB 拒绝**（`COMPOSITION_TOO_LARGE`）。
  - 挂载聚合：**> 64 MB HTML、> 10,000 mounts、> 100,000 elements** 拒绝（每个重复实例、每层嵌套都计数）。
  - 生成的 script/style 另有 **64 MB** 上限。
  - **编译 10 分钟超时**（`COMPILE_TIMEOUT`；可用 `HYPERFRAMES_COMPILE_TIMEOUT_MS` 改）。
  - 页面忙 `CAPTURE_PAGE_BUSY`（`--workers 1` 缓解）；页面崩/OOM `CAPTURE_PAGE_CRASHED`（`--workers 1` 或 `--low-memory-mode`）；脚本错误 `COMPOSITION_SCRIPT_FAILED`；不可恢复 `RENDER_BLOCKED`；`window.__hf.buildReady` 拒绝 → `COMPOSITION_SETUP_REJECTED`。
  - 性能：**4K 每帧约慢 4 倍、文件大 3–5 倍**；4:4:4 文本/UI 约 2 倍、整画素材约 3.5 倍；4K 不能与 HDR 同趟；GIF 无音且 ≤30 fps。
  - 渲染默认 1920×1080 / 30fps / `looks`（CRF 16）；**渲染是 user-gated**：“the agent pauses at preview and renders only when you approve”。
  - 本地渲染链：`lint` → `check` → `render`；能力面还有 `preview` / `snapshot` / `timeline` / `browser ensure` / `cloud render` / `lambda` / `cloudrun`。
- **为什么它同样不是完整自媒体链路**：同 Remotion，没有 claims/证据/版权/审稿/配音风格/整集账面/人审；而且它自带的 `deliver` 哲学是“渲染成功 + 抽帧看 + 写 REVIEW.md”，与 ContentOps 的 `receipts/` + `production_ready:false` 不是一套。
- **作为“信息图/文字动效/卡片动效镜头渲染器”的前提**：
  - 版本必须与仓内 pin 一致（当前导入器只认 `0.8.222`，而 CLI/生态已是 `0.10.x` → 需要一次明确的 pin 决策）；
  - 必须走适配器而不是 `npx … render`（要有 spec、context_sha256、composition 文件 SHA 清单与来源白名单——`hyperframes_import.py:186-217` 已有）；
  - 产物必须满足 `check_motion_sample`（2–8 s、静音、1080×1920、CFR 30）——超时会直接顶到 16 MB / 10,000 mounts 的硬限制，所以**镜头要小**；
  - headless browser 性能：每帧 seek + screenshot，30 s 的片子官方说“a minute or two”，不适合整集 3 分钟 × 多轨。
- **作为“整集合成器”要补的工程前提**：真实录屏/B-roll 作为 `<video>` 轨道、与旁白时钟对齐、SRT/ASS 级字幕（它的 captions 是自己的一套）、BGM ducking、以及与现有 Easel 交付链的互斥（违背“唯一 compositor”不变量，`docs/MOTION-WORKFLOW-SPEC.md:17-21`）。技术上可行（Apache-2.0、无按次费），但代价 = **重写 Easel 已经跑通的那一层**，并失去现有 `compose` attempt 身份链（`m5_compose_stage.py:41-64`）。

### B.4 三者横向对比（只列与“分层”有关的）

| 维度 | Easel `assemble.py` (v0.3.0) | Remotion (4.0.55x) | HyperFrames (0.10.x) |
|---|---|---|---|
| 许可 | Apache-2.0（skill 层；仓库 `agpl_vendored: gzh-design`，`easel-pins.json:41-43`） | 自定义两档（个人/≤3 人免费；其它需 Company License；禁止转售派生）；`@remotion/player` 同许可，**非 MIT** | Apache-2.0，无按次费/无规模阈值 |
| 输入 | storyboard JSON（镜=图或片） | React 组件 + props | HTML + `data-*` + 可寻址动画 |
| 最小时间单位 | 镜 | 帧 | clip（`data-start`/`data-duration`）+ 帧级 seek |
| 每镜运动 | 只有 static / Ken Burns（固定 1.08） | 任意（React + 插值） | 任意（GSAP/CSS/Lottie/Three…可寻址） |
| 音频 | 内置 narration+BGM ducking+sfx | `<Audio>`/`<OffthreadVideo>`，需自己写混音 | `<audio>` 帧混音，需 `id` |
| 字幕 | 内置 caption→SRT→ASS 烧录 | 需自己写（有 captions 工具链） | 自带 captions 约定（非 ASS） |
| 渲染 | FFmpeg（快，确定性） | headless Chrome 逐帧 | headless Chrome 逐帧 + FFmpeg |
| 硬限制 | 无显式上限 | 无官方硬限制（成本线性） | 16MB/文件、64MB/挂载、10k mounts、100k elements、10min 编译 |
| 确定性 | 强（ffmpeg filter） | 需自己避免时钟/随机 | 强制禁令（禁 `Date.now`/未种子 random/timer/`repeat:-1`） |
| 适合层 | **L2** | L1（+可选 L2；player→预览） | L1 |

---

## C. 引擎分层结论与“止乱 + 统一契约”设计方案

### C.1 严格四层模型（把每个引擎对号入座）

```
L0 素材/媒体生成层     TTS 旁白 · 图片 · 视频生成 · 录屏采集 · BGM/SFX 检索
      ↓ 资产（带 rights_ref / sha256 / evidence_capable）
L1 镜头/子片渲染层     Remotion · HyperFrames · Huashu Art Motion · Manim · (Motion Canvas 仅导出导入)
      ↓ 2–8 s 静音、确定性、check_motion_sample 通过、有 receipts/animation-<asset>.json 的“镜头子片”
L2 整集时间轴合成层    Easel assemble（唯一）  ← 真实录屏/B-roll/子片/旁白/BGM/SFX/SRT 按一个 Timeline IR 合成为母版
      ↓ final/<slug>.mp4 + compose attempt（SHA-256 / PROMOTED）
L3 交付与审核层        qc_video / qc_visual（抽帧/contact sheet）· 人审 · 平台多规格派生
```

**为什么 Remotion / HyperFrames 与 Easel 不是同一层**
- 它们的输出在仓库契约里被定义为“generated visual support”，**不是录屏、不能承载 claim**（`animation_backend.py:1-11`；`build_receipt()` 的 `evidence_usable:false / counts_as_real_recording:false`，`:972-1004`）。
- 它们的输入是“单镜视觉”，而 L2 要解决的是“**把真实录屏、B-roll、子片、旁白、字幕按同一时钟对齐，并给出整集回执**”。Easel 已经实现了后者的关键部分（按旁白时长均分、BGM ducking、字幕烧录、拼接、attempt 身份）；Remotion/HyperFrames 要实现这些等于重做。

**若要用 Remotion 当整集合成器（备选，需条件）**
- 条件（缺一不可）：① 新增 `contentops.render-plan/v1` 决议，明确“compositor = remotion:4.0.551”；② 用 `@remotion/player` 只做预览，不产出成片；③ 把 Easel 的 narration/BGM ducking/ASS 字幕语义以 React 侧等价物实现并加测试；④ 保持 `m5_compose_stage.py:41-64` 的 attempt 身份链（需新增 Remotion 版的 `run_id/storyboard_sha256/output_sha256/PROMOTED` 回执）；⑤ 走过独立 ADR（因为会打破 `docs/MOTION-WORKFLOW-SPEC.md:17-21` 的“唯一 compositor”不变量）。
- 代价：整集 3 分钟 = 5400+ 帧 headless 截图，每帧带浏览器开销；与 Easel 现有 `resolve_easel` / `verify_easel_runtime` / `compose attempt` 体系并行维护；许可要记录 Free vs Company。
- **不建议在 2026-12 这个时点做**：收益（更好的整集动效）可以在 L1 获取，成本（重写 + 破不变量 + 许可记录）全部落在 L2。

### C.2 统一 Timeline IR（镜头级 + 轨道级 schema 提案）

> 原则：**不是新起炉灶**。`MediaManifest` 已有 `assets[]` + `timeline[]`（每 placement 恰好一个 `active_asset_id`），`quality_gate.py:265,348-465` 已强制“一个 manifest，一条时间线”。Timeline IR 是它在**渲染侧的投影**：L1/L2 读同一份，Qc/人审绑定同一份 digest。

```jsonc
{
  "schema": "contentops.timeline-ir/v1",
  "project_id": "x-superplay-1024",
  "account_slug": "x-superplay-1024",
  "target": {"width": 1080, "height": 1920, "fps": 30, "codec": "h264", "pix_fmt": "yuv420p"},
  "master_clock": {
    "state": "MEASURED_NARRATION",
    "narration_asset": "project://assets/narration/voice.wav",
    "sha256": "<64-hex>",
    "duration_s": 61.84
  },

  "render_plan": {
    "schema": "contentops.render-plan/v1",
    "decided_by": "preflight",                     // 只允许 preflight；agent 不得改
    "inputs_sha256": "<digest of motion/narration/storyboard/script>",
    "compositor": {"id": "easel", "pin": "v0.3.0", "commit": "bb3c8ff0463f36c202454d719?…"},
    "clip_backends_allowed": ["remotion", "huashu-art-motion", "manim"],
    "fallback_policy": "NONE",                     // 禁止静默 fallback
    "preflight_receipt": "receipts/m5-preflight.json"
  },

  "tracks": [
    {"id": "V1", "kind": "video",     "z_index": 0,  "role": "BASE"},
    {"id": "V2", "kind": "broll",     "z_index": 10, "role": "CUTAWAY"},
    {"id": "O1", "kind": "overlay",   "z_index": 20, "role": "CALLOUT"},
    {"id": "C1", "kind": "captions",  "z_index": 30, "role": "BURN_IN"},
    {"id": "A1", "kind": "narration", "z_index": null, "role": "VO"},
    {"id": "A2", "kind": "bgm",       "z_index": null, "role": "MUSIC", "duck_db": -12},
    {"id": "A3", "kind": "sfx",       "z_index": null, "role": "FX"}
  ],

  "items": [
    {
      "id": "beat-01/V1",
      "track": "V1",
      "placement_id": "beat-01",
      "scene_type": "recording_mark",              // 见下枚举；与 shot_type 兼容表对齐
      "clip": "project://assets/generated/remotion/beat-01.mp4",
      "source": {"kind": "generated_clip", "asset_id": "beat-01", "sha256": "<64-hex>"},
      "start": 0.000, "duration": 3.200,
      "in": 0.000, "out": 3.200,
      "motion": {"type": "static", "zoom": null, "pan": null, "ease": null},
      "transform": {"scale": 1.0, "x": 0, "y": 0, "rotate": 0},
      "z_index": 0,
      "opacity": 1.0,
      "volume": 1.0,
      "fade": {"in_s": 0.15, "out_s": 0.15},
      "render_backend": {
        "id": "remotion", "version": "4.0.551",
        "render_entry": "scripts/animation_render.py",
        "receipt": "project://receipts/animation-beat-01.json",
        "fingerprint": "<clip-fingerprint>"
      },
      "evidence_ref": null,                        // 生成物永远 null
      "rights_ref": "project://sources/source-refs.json#ref-<id>",
      "generated": true,
      "evidence_capable": false,
      "human_review": "PENDING_FOUNDER_REVIEW"
    }
  ],

  "captions": {"srt": "project://assets/subtitles/voice.srt", "style_source": "account_dna"},
  "audio_mix": {"bgm_volume": 0.25, "duck": {"threshold": 0.03, "ratio": 8}},
  "governance": {"production_ready": false, "publish_authorized": false}
}
```

**字段约束（建议写进测试）**
- `tracks[].kind ∈ {video, broll, overlay, captions, narration, bgm, sfx}`；每类至少一条；轨道级 `z_index` 只对视觉轨有效。
- `items[].scene_type` 与 `animation_backend.SHOT_COMPATIBILITY`（`:94-104`）同枚举：`annotation` / `comparison` / `title_card` / `architecture` / `agent_flow` / `math` / `attention` / `code_card` / `recording_mark`，另加 L2 专用的 `source_screenshot` / `recording` / `broll` / `still`。
- `items[].render_backend` 必须与 `render_plan.clip_backends_allowed` 一致；`generated=true` 的 item 必须 `evidence_capable=false`（对应现有 `GeneratedAssetEvidenceError`），`evidence_ref` 必须为 null。
- `sha256` 同时出现在 `master_clock.sha256`、`items[].source.sha256`、`items[].render_backend.fingerprint`——这三者进 QC 摘要，任一变更 → 下游人审失效。
- `rights_ref` 对生成物指向 `source-refs.json` 的声明；对真实素材要求 `permission ∈ {OWNED, CREATED_BY_OWNER, USER_PROVIDED_LOCAL, LICENSED…}`（与 `hyperframes_import.py:128`、`animation_render.py:427-430` 同集合）。
- 兼容性：`MediaManifest.timeline[]`（`active_asset_id`）是 IR 的“资产选择”子集；建议 IR 由 `timeline` + `render_plan` + `master_clock` 派生，不另存“第二份时间线”。

### C.3 引擎路由与锁定（扩展 `motion_backend`，不另起炉灶）

现有机制（`src/contentops/workflow/motion_backend.py`）已经具备全部必要零件：
- `resolve_motion_backend()`（`:115-190`）：优先级 `explicit none` > 项目 `motion` > 账号 DNA > intent > unset；不支持的后端与临时换 Huashu 引擎 **fail closed**。
- `inputs_sha256`（`:158-159`）绑定 `project_motion/intent_motion/account_slug/dna_motion`。
- `load_preflight_backend()`（`:193-241`）：回执 schema 不符、`problems` 非空、未 `READY` → `MOTION_PREFLIGHT_BLOCKED`；`inputs_sha256` 变化 → `MOTION_PREFLIGHT_STALE`。
- `require_preflight_backend()`（`:244-257`）：没有 preflight 就 `MOTION_PREFLIGHT_REQUIRED`。
- `m5_preflight.run_preflight()`（`m5_preflight.py:146-164`）写 `receipts/m5-preflight.json` 并在 `BLOCKED` 时抛错。

**建议的扩展（最小改动、向后兼容）**
1. **升版本、扩 schema**：`contentops.motion-backend/v1` → 新增 `contentops.render-plan/v1` 作为 `m5-preflight.json` 的 `checks.render_plan` 子块：
   ```jsonc
   {
     "schema": "contentops.render-plan/v1",
     "compositor": {"id": "easel", "pin": "v0.3.0", "commit": "bb3c8ff…"},
     "clip_backend_default": "huashu-art-motion",
     "clip_backend_per_shot": {"beat-03": "remotion"},
     "allowed_shot_types": {"huashu-art-motion": ["architecture","agent_flow","annotation","comparison","title_card"]},
     "forbidden": ["motion-canvas", "huashu-motion"],
     "fallback_policy": "NONE",
     "inputs_sha256": "<digest(project.yaml motion, account DNA motion_profile, script.json, narration timeline, storyboard roles)>"
   }
   ```
2. **一次选定、写 digest、过期即 BLOCKED**：沿用 `load_preflight_backend` 的比对方式，把 `inputs_sha256` 纳入 `timeline-ir` 与 `render-plan`；`m5_motion_stage` 在循环前**再次**校验（现在它只在 `:335-336` 加载一次）。
3. **禁止 agent 临时换引擎**：三个 L1 CLI（`animation_render.py` / `manim_render.py` / `huashu_motion_adapter.py`）加一个**必填**参数 `--preflight-receipt`（或环境变量 `CONTENTOPS_PREFLIGHT_RECEIPT`），缺失/过期 → `BLOCKED`；无 preflight 的“裸跑”只允许 `--preview`（写到 `work/`，永不进 `assets/generated`、永不登记）。
4. **禁止静默 fallback**：`select_backend()` 现有 `_declared_fallback`（`animation_backend.py:242-250`）只在调用方**显式声明**时生效——保持；但在 `render-plan` 的 `fallback_policy == "NONE"` 时直接拒绝一切 fallback（包括 `--force-render`）。
5. **统一原子候选替换 + SHA-256 绑定 QC + 人审失效链**（把现有三处先例合成一条通用协议）：
   - 先例一：`m5_motion_stage.py:670-681` `restore_clip_files_on_error`（失败回滚）；
   - 先例二：`m5_motion_stage.py:694-701` `forced_render_digest`（强刷必须 EXECUTED + 新字节与回执一致）；
   - 先例三：`m5_compose_stage.py:41-64` `M5_COMPOSE_ATTEMPT_IDENTITY_REQUIRED`（4 个 SHA + `PROMOTED`）。
   - 协议：**任何 backend 产出 → 先写候选（`assets/generated/<group>/<asset>.mp4.<attempt>.candidate`）→ `check_motion_sample` → 写到正式名（原子 rename）→ 写 `receipts/<backend>-<asset>.json`（含 `output_sha256/fingerprint/inputs_sha256`）→ 更新 `sources/assets.json` / `script/assets.json` / `work/m45/<backend>-media-manifest.json` → 今日 `human-review.json` 中引用旧 SHA 的记录自动标 `STALE`**。
   - 人审失效：现有 `m5_production` 的 `compose attempt` 与 `human-review.json` 已按 digest 绑定；在 `timeline-ir` 出现后，**IR 的 `master_clock.sha256` + 所有 items 的 `source.sha256` + `output_sha256`** 组成一个 `edit_digest`，人审回执必须记录 `edit_digest`，任一变化 → `PENDING_FOUNDER_REVIEW` 重置。

### C.4 收敛处置表

| 引擎/入口 | 处置 | 限定条件 | 理由 |
|---|---|---|---|
| **Easel `assemble.py`**（`scripts/assemble_easel.py`） | **主推：唯一 L2 合成器** | 继续 FROZEN v0.3.0；保持 attempt 身份链；只通过 `m5_compose_stage.stage_compose` 调用 | 已经融合旁白/BGM ducking/字幕烧录/拼接/回执；`docs/MOTION-WORKFLOW-SPEC.md:17-21` 的不变量 |
| **Remotion**（`scripts/animation_render.py`，4.0.551） | **主推：L1 镜头渲染器**（数据驱动/公式/代码/3D 类镜头） | 保留；补 `--preflight-receipt`；补 `@remotion/player` 许可记录；`license` 字段写 `free_individual_or_<=3_employees` | 模板已接、fingerprint 缓存已接、sample QC 已接 |
| **`@remotion/player`** | **仅预览**（工作台浏览器实时预览器候选） | 不产出成片；不计入渲染回执；许可证同 Remotion License（非 MIT） | 浏览器内播放，无渲染成本 |
| **HyperFrames**（`hyperframes_import.py`，0.8.222） | **保持“只导入不渲染”**；若要启用渲染，必须单独 PR + pin 决策（0.8.222→0.10.x），走新适配器 + `render_plan` + 硬限制检查 | 版本严格等于 baseline；composition 文件 SHA 清单与来源白名单；产物必须 2–8 s 静音 | 版本三条线冲突；当前导入器已写好、风险最低；启用渲染等于新增 L1 backend |
| **Huashu Art Motion**（`huashu_motion_adapter.py` + `huashu_render.py`，1.2.0/宿主 1.3.2） | **主推：L1 主力镜头渲染器**（1024 账号 DNA 默认后端，`config/accounts/x-superplay-1024.json:130-131`） | 只走 adapter（`huashu_render.py` 的 favicon 补丁是唯一例外）；产物写 `assets/generated/huashu/`；`--expected-duration` 必须来自 `planned_visual_slots` | 已有完整上游能力（36 风格/9 语法/8 可参数化片段）+ 自带 lint/qa/deliver 门，可映射到 L3 |
| **Huashu Motion**（`huashu_motion_backend.py` **和** `huashu_motion_adapter.py` 中 `huashu-motion` 分支，0.3.1） | **冻结，不再扩展**；现有项目可继续跑 | 补齐 `_validate_retained_motion_plan` 的时长校验（`m5_motion_stage.py:224-230` 的 `continue`）；禁止新建项目选用 | 两套 Huashu 并存造成认知负担；`huashu-motion` 有未校验缺口 |
| **Manim**（`manim_render.py`，0.22.1） | **限定镜头类型可用**（`math` / `attention` 之外一律不可用） | 隔离 venv 锁；`definition_source` 必须绑定可信源；LaTeX 保持 `NOT USED` | 代码已完整，但 venv 在 `D:/AI-Outputs/...` 绝对路径（`runtime/manim.lock.json:10-11`），可移植性差 |
| **Motion Canvas**（`motion_canvas_adapter.py`，3.17.2） | **仅实验沙箱 / 编辑器导出导入** | 永不 headless；`vite build` 只记 `COMPILE_EVIDENCE` | 无官方 headless CLI，目前 `extensions/motion-canvas` 无 `src/` |
| **`scripts/render_film.py`** | **弃用合并**：仅保留为“animatic 预览”工具；移出 M5/入口清单；产物永不可登记 | 文件名加 `-animatic`；禁止作为 `qc_video` 输入 | 它自己声明不是帧精确（`:94-95`），却被列为可运行入口，最容易被 agent 误用成“出片” |
| **`scripts/build_motion_film.py` / `scripts/build_code_animation_sample.py`** | **冻结为历史样片/测试夹具**；新项目不再走 | 它们已通过 `assemble_easel.run` 合成（`build_code_animation_sample.py:524-525`），不是第二个合成器 | 避免“旧编排链”与 M5 双轨 |
| **`scripts/produce_video.py`** | **降级为诊断入口**（文档已如此声明，`:12-16`）；在 `--help`/README/策略里明确“不要直接调用” | — | 绕过 6 道生产门 |
| **`src/contentops/media/motion_handoff.py`（MotionClone/HyperFrames 0.8.33）** | **保留为外部握手契约**（`ACCEPTED_FOR_REVIEW`，不入 manifest） | 不得作为“渲染结果”复用；若要入 manifest 需先通过 `hyperframes_import` 或 L1 路径 | 它是“别人渲染、我们验收”的外部工具，不在本机链路 |
| **宿主直接 CLI**（`npx hyperframes render` / `npx remotion render` / `npx create-video` / `python render.py`） | **禁止**（见 §C.5） | 只允许在适配器文件内、带 `# contentops-engine-invocation: allowed(<reason>)` 标注的位置出现 | 无 claims/rights/QC/回执 |

### C.5 防绕过：规则 / 脚本 / 技能路由的改动清单（不改上游源码）

**1) 新增仓库策略检查 `scripts/check_engine_invocation.py`（注册进 `config/ci/test-suites.json` 与 `scripts/dev_check.py`）**
- 扫描 tracked 文本文件（`scripts/`、`src/`、`config/`、`extensions/`、`tests/`、`docs/`、`.github/`），命中以下 token 即报错，除非所在 `file:line` 在白名单：
  - `npx hyperframes`, `hyperframes render`, `hyperframes share`, `hyperframes cloud`, `hyperframes lambda`, `hyperframes cloudrun`
  - `npx remotion`, `remotion render`, `@remotion/cli`, `remotion-cli.js`, `@remotion/player` 的渲染用法
  - `python -m manim render`, `manim render`
  - `huashu` 的 `render.py` / `engine/render.py`（只允许 `scripts/huashu_render.py` 与 `scripts/huashu_motion_backend.py`）
  - `create-video@latest`, `create-video`
  - `ffmpeg -f concat` 直接拼接（只允许 `scripts/render_film.py` 预览 与 `scripts/assemble_easel.py` 相关工作区）
- 白名单用 `# contentops-engine-invocation: allowed(<reason>)` 行级标记，并要求该行位于允许文件内；**`docs/` 与 `skills/` 命中也报错**（防“文档教会 agent 复制命令”）。
- 与现有检查并列：`scripts/check_subprocess_policy.py`（隐藏窗口、`shell=True` 禁令，`SKILL.md` 已述）、`scripts/check_repo_policy.py:119`（`.hyperframes` 等本地状态目录）、`check_repo_secrets.py:190`（测试夹具白名单）。

**2) 扩展 `scripts/check_subprocess_policy.py`（或新增姊妹检查）**
- 现有检查针对 Python 代码里的 `subprocess`/`os.system` 调用（`check_subprocess_policy.py:82,99-251`）。新增一条**命令级规则**：脚本里 `hidden_run([...])` / `subprocess` 的 argv 若包含 `npx`、`node` + `remotion-cli.js`、`-m manim`、`engine/render.py`，必须出现在白名单文件，并带 `# contentops-engine-invocation: allowed(...)`。
- 明确禁止 `shell=True` 下拼 `npx hyperframes …`（现有策略已禁 `shell=True` 用于后台子进程，补一条测试断言）。

**3) 宿主 hook（与 AgentGovernance 的 `PreToolUse` 同模式，写进全局 policy 而非仓内）**
- 拦截 `Bash`/`PowerShell` 中匹配 `^\s*(npx|pnpm dlx|bunx)\s+(hyperframes|remotion|create-video)`、`\bremotion\s+render\b`、`\bhyperframes\s+(render|cloud|lambda|cloudrun)\b`、`-m\s+manim\s+render`、`huashu.*render\.py` 的命令，除非 `cwd` 位于 `projects/<slug>/work/preview/` 之类的临时目录且命令带 `--preview`。
- 提示语固定为：“渲染请走 `python scripts/m5_production.py projects/<slug>`（或 `scripts/animation_render.py` 等适配器，且需 `receipts/m5-preflight.json`）”。

**4) 技能路由（`scripts/skill_route.py` + `runtime/skill-registry.json` + `runtime/content-skill-status.json`）**
- `runtime/skill-registry.json` 现有 `authoring`（`:10-22`）只登记了两个 engine；把 `remotion-*` 与 `hyperframes*` 的宿主 skills 全部标为 `mode: "AUTHORING_ONLY"`、`execution: "FORBIDDEN_DIRECT"`、`execution_authorized: false`，并加入 `redirect_to: "scripts/m5_production.py"`。
- 在 `skill_route.py --resolve` 的输出里为这些 skill 增加 `render_entry` 字段（指向仓库适配器），并维持 `execution_authorized: false`（`skill_route.py:848-883` 已有该字段）。
- `scripts/check_skill_references.py` 增加：当宿主共享 store 中的 `hyperframes*/SKILL.md` / `remotion-*/SKILL.md` 出现新的渲染命令而 `runtime/content-skill-status.json` 未登记时失败（该文件当前已记录“本 checkout 不携带这些 skill 引用的路径”，它是现成的登记位置）。

**5) 文档与规则（不改上游）**
- `AGENTS.md:45` 的 motion authoring 段后追加一句：“读完参考后不要直接运行 `npx hyperframes render` / `npx remotion render`；渲染只通过 `scripts/m5_production.py` → 适配器。”
- `docs/MOTION-AUTHORING-HYPERFRAMES.md:4` 的 `Reference: 0.10.46` 与 `runtime/media-use-runtime-baseline.json` 的 `0.8.222` 版本差异，建议显式加一行 “作者读的版本 ≠ 仓内可执行版本”；或把 guide 的 `Reference` 对齐到可执行 pin，并同步 `runtime/skill-registry.json:15`。
- `config/accounts/x-superplay-1024.json:407` 的 `re-express in HyperFrames, never run its Remotion assets` → 改为 `re-express through the pinned clip backend (huashu-art-motion|remotion); never run a host skill's render command`，消解与 `huashu-art-motion` 默认后端的冲突。
- `docs/MOTION-WORKFLOW-SPEC.md:17-21` 后补“L1/L2/L3 分层 + `contentops.render-plan/v1` + `contentops.timeline-ir/v1`”段落（Tier-1 需 zh-CN 镜像同步）。

**6) 产物侧（让“绕过”无收益）**
- `qc_video.py` / `qc_visual.py` 增加“孤儿 MP4 检测”：`projects/*/final/*.mp4` 与 `projects/*/assets/generated/**/*.mp4` 若无同名 `receipts/*.json`（含 `sha256`）→ 视为 `UNREGISTERED_ARTIFACT`，不进入 QC 结论、不进入 `compose` 输入。
- `m5_compose_stage.stage_compose` 已要求 attempt 身份（`:41-64`）——保持；新增对 `timeline-ir` digest 的比对。
- `scripts/check_untracked_projects.py` 增加：未登记 `receipts/render-plan.json` 的新 `projects/<slug>` 不允许提交。

### C.6 给 Founder 的 5 个拍板问题（每题附推荐选项；回复“yes”=接受推荐）

1. **“Easel `assemble.py` 是唯一 L2 整集合成器，Remotion / HyperFrames / Huashu / Manim 只做 L1 镜头子片” —— 是否确认？**
   推荐：**yes**。理由：`docs/MOTION-WORKFLOW-SPEC.md:17-21` 已有此不变量；代码已按此实现（`m5_motion_stage.py:644-669`）；L2 的旁白/BGM ducking/字幕烧录/attempt 身份链只有 Easel 有。
2. **HyperFrames 在仓库内是否保持“只导入不渲染”（0.8.222），直到单独决策升级到 0.10.x？**
   推荐：**yes（保持只导入）**。理由：仓内三条版本线（0.8.33 / 0.8.222 / 0.10.46）与 npm 0.10.84 并存；`hyperframes_import.py:179-184` 只认 0.8.222；启用渲染 = 新增 L1 backend + 新 pin + 16MB/10k mounts 硬限制 + headless 成本；当前无“必须用 HTML 渲染”的阻塞需求。
3. **Remotion 许可事实是否按以下记录并据此继续使用：Founder 为个人/≤3 人组织 → 适用 Remotion Free License；`@remotion/player` 非 MIT、同属 Remotion License；不转售/再许可 Remotion 派生？**
   推荐：**yes**。补充动作：`runtime/remotion.lock.json` 增 `license_applicability: "free_individual_or_le_3_employees"` 与 `player_license: "SEE LICENSE IN LICENSE.md (non-MIT)"`；移除/规避 `remotion-license` skill 里“引导 MCP 购买”的自动路径（只由人决定）。
4. **是否允许“同一集内 hybrid backend”（不同镜头用不同 L1 引擎），但必须由 preflight 一次决议、写进 `receipts/m5-preflight.json`、且只允许 `SHOT_COMPATIBILITY`（`animation_backend.py:94-104`）声明过的组合？**
   推荐：**yes（允许但受限）**。理由：现有 `payload.backend = "hybrid"`（`m5_motion_stage.py:721-729`）已经存在；`select_backend()` 的 `INCOMPATIBLE_BACKEND` 已经兜底；风险只是“默认单引擎”需要显式 per-shot 才变 hybrid。
5. **是否接受以下收敛处置并立即可做：`huashu-motion` 冻结不扩（补掉 `m5_motion_stage.py:224-230` 的跳过缺口）；`manim` 限 math/attention；`motion-canvas` 只做编辑器导出导入；`render_film.py` 仅预览/弃用；`build_motion_film.py`/`build_code_animation_sample.py` 冻结为历史夹具；新增 `check_engine_invocation.py` + 宿主 hook + skill 路由重定向 + 孤儿 MP4 检测？**
   推荐：**yes**。这是一次性收敛清单，改动都不触碰上游源码，全部落在仓库策略/脚本/配置与宿主 hook。

---

## 附录：证据索引（便于主控复核）

**仓库（本 worktree）**
- `src/contentops/workflow/motion_backend.py:18-19,115-190,193-241,244-257`
- `src/contentops/workflow/m5_preflight.py:21-22,35-137,146-164`
- `src/contentops/workflow/m5_motion_stage.py:34-50,224-230,278-731`（重点 `:317-345`, `:410-414`, `:644-701`）
- `src/contentops/workflow/m5_compose_stage.py:24-101`
- `src/contentops/media/animation_backend.py:30-34,44,71-104,171-250,875-925,1137-1191,1194-1291`
- `src/contentops/media/hyperframes_import.py:1-7,34,179-208,242-250,278-385`
- `src/contentops/media/motion_handoff.py:1-18,35-39,101-120`
- `src/contentops/media/quality_gate.py:265,276-327,348-465`
- `src/contentops/media/motion_sample.py:27-28,101-156`
- `scripts/animation_render.py:1-7,44-45,121-135,799-1105`
- `scripts/manim_render.py:1-22,118-135,510-728`
- `scripts/huashu_render.py:1-8,47-90`；`scripts/huashu_motion_adapter.py:1-9,45-52`；`scripts/huashu_motion_backend.py:2-7,32-33`
- `scripts/motion_canvas_adapter.py:1-17`；`scripts/render_film.py:1-24,52-96`
- `scripts/assemble_easel.py:1-28,55-86`；`scripts/build_code_animation_sample.py:1-43,524-525`
- `scripts/build_motion_film.py:1-30`；`scripts/produce_video.py:1-26`
- `scripts/skill_route.py:822-883,898-924`；`runtime/skill-registry.json:10-22`
- `scripts/check_repo_policy.py:119,171-188`；`scripts/check_repo_secrets.py:190`；`scripts/check_subprocess_policy.py:82,99-251`
- `runtime/remotion.lock.json`, `runtime/huashu-motion.lock.json`, `runtime/manim.lock.json`, `runtime/motion-canvas.lock.json`, `runtime/easel-pins.json`, `runtime/media-use-runtime-baseline.json`
- `config/accounts/x-superplay-1024.json:130-131,403-407`
- `docs/MOTION-WORKFLOW-SPEC.md:17-21,30-35,111-113`；`docs/CURRENT-STATE.md:19`；`docs/MOTION-AUTHORING-HYPERFRAMES.md`；`docs/MOTION-AUTHORING-REMOTION.md`
- `extensions/animation-remotion/package.json:11-16`、`extensions/animation-remotion/SKILL.md:20`、`extensions/animation-remotion/src/*.tsx`（7 文件）

**Easel v0.3.0（只读副本 `Video-550-round-2/.runtime/easel-v030/`）**
- `skills/builtin/auto-short-video/SKILL.md:1-76`
- `skills/builtin/auto-short-video/scripts/assemble.py:1-26,198-290,292-457`

**本机 skills（只读）**
- `~/.agents/skills/hyperframes/SKILL.md`、`hyperframes-cli/SKILL.md`、`hyperframes-core/SKILL.md`、`remotion-render/SKILL.md`、`remotion-create/SKILL.md`、`remotion-studio/SKILL.md`、`remotion-license/SKILL.md`、`huashu-art-motion/SKILL.md`、`video-shotcraft/SKILL.md`
- `~/.codebuddy/skills/` 有 `hyperframes*` 6 个 + `remotion-to-hyperframes`（无 `remotion-*`）；`~/.agents/skills/` 有 `remotion-*` 14 个 + `hyperframes*` 6 个 + `huashu-art-motion`
- `~/.hyperframes/install-state.json`（`markerAt: 2026-08-04`）；`~/.hyperframes/cache/`（482 个文件）

**公开一手来源（2026-12-31 抓取）**
- `api.github.com/repos/heygen-com/hyperframes`（Apache-2.0，117,434 stars，pushed 2026-12-31）
- `api.github.com/repos/remotion-dev/remotion`（NOASSERTION/"Other"，82,709 stars）、`releases/latest` → `v4.0.553`（2026-12-30）
- `raw.githubusercontent.com/remotion-dev/remotion/main/LICENSE.md`、`packages/core/LICENSE.md`、`packages/core/package.json`、`packages/player/package.json`（`license: "SEE LICENSE IN LICENSE.md"`）、`packages/player` 目录无 LICENSE 文件、`registry.npmjs.org/@remotion/player/latest`（4.0.553）
- `remotion.dev/docs/calculate-metadata`、`/docs/offthreadvideo`、`/docs/player`
- `raw.githubusercontent.com/heygen-com/hyperframes/main/LICENSE`（Apache-2.0，Copyright 2026 HeyGen, Inc.）、`README.md`、`docs/guides/rendering.mdx`
- `registry.npmjs.org/hyperframes/latest` → `0.10.84`，Apache-2.0，`engines.node >= 22.19.0`，19 deps + optional `sharp`

**未核实/未安装标记**
- 本 worktree：`.runtime/` 不存在；`extensions/animation-remotion/node_modules` 不存在；`.runtime/hyperframes*` 不存在 → `NOT_INSTALLED_OR_UNVERIFIED`
- Chrome headless shell、Manim venv、Motion Canvas、Huashu 运行时本机安装状态 → `NOT_INSTALLED_OR_UNVERIFIED`（未执行探测）
- 未运行任何测试、未执行任何渲染或 preflight；本报告所有“行为”结论来自代码阅读与官方文档，不是实跑结果。
