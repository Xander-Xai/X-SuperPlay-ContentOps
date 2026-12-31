---
status: experiment
canonical: false
issue: "#251"
date: 2026-12-31
---

# R4 仓库视频链路代码审计与 GitHub Issue 归并地图

> 审计对象：`C:/Users/Administrator/orca/workspaces/X-SuperPlay-ContentOps/video-line-rework`（分支 `research/video-line-workbench`，工作树相对 `main` 含未跟踪 `research/video-workbench/`）。
> 审计方式：**纯静态只读**（`Read`/`Grep`/`Glob`），未执行任何 Python、未调用钩子、未写盘、未访问外网。Issue/PR 事实来自主控快照 `.scratch/pipeline-research/github-issues-snapshot.txt`。
> 证据密度：所有结论给 `file:line`；凡是快照中 `gh` 返回 `ERROR` 的票一律标注 **数据缺失**，不做推断。

---

## 0. 审计摘要（先读这一段）

1. **正式入口 `make_content.py run --mode STRICT` 对任何“标准账号项目”100% 走不通，而且是闭环式的自相矛盾**：门禁 1 `account` 要求 `project.yaml` 与 intent 都必须写 `account_slug`（`scripts/production_gates.py:1076-1086`），`answer` 也会强制写入它（`scripts/production_gates.py:201-208`）；而门禁 7 `runtime_readiness` 又对任何 `intent.account_slug` 非空项目**无条件**追加 `ONLINE_ASR_BLOCKED`（`scripts/production_gates.py:643-649`）。两条一起意味着：**写账号 → 必挂；不写账号 → 也挂**。测试把这一恒失败状态固化为契约：`tests/test_production_gates.py:211-220`（断言完整项目 `check` 只挂 `runtime_readiness` 且 detail 含 `ONLINE_ASR_BLOCKED`）。
2. **coding agent 被结构性逼进旁路**：`src/contentops/easel/driver.py:141-155` 的 `produce-video` 步骤固定调用 `python scripts/produce_video.py --project … --mode STRICT`，而 `produce_video.main()` 在非 `--diagnostic` 时先要求 intent（`scripts/produce_video.py:1113-1124`），再调用同一 `production_gates.runtime_readiness()`（`scripts/produce_video.py:1128-1136`）→ 必然 `PRODUCTION_RUNTIME_NOT_READY` / exit 4。**唯一能出片的口子就是 `--diagnostic`**（`scripts/produce_video.py:1068-1069, 1101-1108, 1113`）。
3. **成片“翻页感”的代码根因已定位**：`stage_storyboard` 默认“一句旁白 = 一个视觉 placement”（`src/contentops/workflow/m5_storyboard_stage.py:180-203`），`build_shots` 对每个 shot 一律写 `"motion": "static"`（`src/contentops/media/storyboard_adapter.py:251-257`），storyboard 顶层硬编码 `"image_motion": "static"`、`"pad_mode": "trim"`、`"engine": "easel"`（`src/contentops/workflow/m5_storyboard_stage.py:328-344`），且该 contract **没有转场字段**。默认旁白回落 SAPI（`src/contentops/workflow/m5_pipeline.py:71-84`）。
4. **工作台三层现状**：`driver.py` 是固定 argv 白名单（不调用 `make_content run`）；`host.py` 的 `HOST_BLOCKED` 由 pin/app/cli/4 个导入依赖/前端构建/字节校验决定；`offline_task.py` 只能写 `drafts/easel-offline-*.md` 的离线 scaffold / evidence draft，**不调用 Agent/模型/网络，也不进入 M5 主链**。
5. **引擎侧没有任何 `engine_registry` / `engine_router` / `compositor.py`**（`Glob` 全仓 0 命中）。`motion_backend.py` 只解析“动效子片（clip）后端”（`huashu-art-motion`/`huashu-motion`/`remotion`/`motion-canvas`/`manim`），治理的是**子片**不是整集合成器；整集合成器在代码里**硬编码为 Easel**。HyperFrames 在仓内只有“导入本地导出短片”的适配器与文档，**没有 Python 渲染接线**。
6. **PRD `docs/PRD-EASEL-V030-FOUNDATION.md` 主张“先换发动机、再换驾驶舱”**，M0/M1/M2 在 §17.2 被记录为“已完成”，但落地的是“受限宿主 + 离线 scaffold 面板”，不是真正能驱动生产的驾驶舱；视频线随后被 #550/#556/#561 等新票接管，而 `ONLINE_ASR_BLOCKED` 又把正式入口锁死。
7. **Issue 地图**给出 22 张票（含 6 张快照 `ERROR` 数据缺失）的归并表与处置建议；**测试接缝**列出 20 个已登记真实 `tests/test_*.py`；**变更回流**列出 9 条与 ADR-007/016/017/021/022/023、规则 5/6、8 门禁顺序的冲突，每条给 2–3 个可选解 + 推荐项。

---

## 1. 审计范围、方法与数据缺口

| 维度 | 内容 |
|---|---|
| 代码范围 | `scripts/{production_gates,make_content,produce_video,m5_production,run_v1,assemble_easel,brief_to_m5,easel_host}.py`；`src/contentops/workflow/{m5_pipeline,m5_script_stage,m5_storyboard_stage,m5_compose_stage,m5_finalize,m5_transaction,motion_backend,m5_preflight,m5_motion_stage,m5_narration_stage,m5_stage_runner}.py`；`src/contentops/easel/{driver,host,offline_task}.py`；`src/contentops/media/{storyboard_adapter,animation_backend,hyperframes_import,motion_handoff}.py`；`src/contentops/script/m5_bridge.py` |
| 文档范围 | `AGENTS.md`（规则 5/6/8/12/13）、`docs/PRD-EASEL-V030-FOUNDATION.md`、`docs/MOTION-WORKFLOW-SPEC.md`、`docs/PRD.md`、`docs/adr/ADR-007,016,017,021,022,023` |
| 测试范围 | `config/ci/test-suites.json`、`tests/test_production_gates.py`（局部） |
| Issue 数据 | `.scratch/pipeline-research/github-issues-snapshot.txt`（710 行，含 #251、#173(ERROR)、#199、#253、#290(ERROR)–#295(ERROR)、#311、#319、#320、#437、#464、#550、#552(ERROR)、#554–#557、#561、PR #423） |
| **数据缺口** | 快照中 `### #173 ERROR`、`#290 ERROR`、`#292 ERROR`、`#293 ERROR … TLS handshake timeout`、`#295 ERROR`、`#552 ERROR`；`### #251 sub_issues:` 后**为空**（GraphQL sub-issues 未返回）。这些票的 state/labels/正文/评论**不可用**，下表标注“数据缺失”，修复建议需主控复抓 `gh issue view` 补齐。 |
| **未做** | 未运行任何命令/测试（宿主限制）；所有“会失败/会通过”的结论均为**代码路径静态推导**，不是实跑证据。 |

---

## 2. 正式入口恒失败链（任务 1）

### 2.1 门禁定义（8 项，顺序即契约）

`scripts/production_gates.py:56-65`：

```python
GATES = ("account", "copy_review", "evidence_links", "asset_sufficiency",
         "avatar_bookends", "style_audio", "runtime_readiness", "precopy_research")
```

`check()` 按 `1..8` 顺序追加结果（`scripts/production_gates.py:1076-1146`），`ok = all(row["ok"] for row in results)`（`:1148`）。`require()` 在任意失败时抛 `GateError("PRODUCTION_GATES_BLOCKED", …)`（`:1162-1168`）。

### 2.2 恒失败的两个锚点

| # | 位置 | 断言 | 后果 |
|---|---|---|---|
| A | `scripts/production_gates.py:1076-1086` | `ok = slug == intent.get("account_slug") and configured == slug`，其中 `configured = _project_yaml_value(project, "account_slug")` | 想把账号门禁做绿，`project.yaml` 与 intent 必须写同一个 DNA slug（如 `x-superplay-1024`） |
| B | `scripts/production_gates.py:643-649` | `if intent.get("account_slug"): problems.append("ONLINE_ASR_BLOCKED: …")` | 只要 `account_slug` 非空，`runtime_readiness.ok` **永远为 False** |
| C | `scripts/production_gates.py:201-208` | `apply_project_config`：`slug = intent["account_slug"]`，`if not current: additions.append(f"account_slug: {slug}")` | `answer` 必然把 `account_slug` 写进 `project.yaml`，A/B 同时触发 |
| D | `tests/test_production_gates.py:211-220` | `test_complete_project_still_blocks_automated_video_without_authorized_asr`：断言 `report["ok"] is False`、仅 `runtime_readiness` 挂、detail 含 `ONLINE_ASR_BLOCKED` | 这个“无解”状态被测试锁死，任何“让生产可跑”的修改都会红 |
| E | `scripts/production_gates.py:835-840` 附近（`runtime_readiness` 开头 `for rel in ("script/script.json","sources/assets.json","script/claims.json")`，`:633-635`） | 即便绕过 A/B，缺三件套也会挂 `runtime_readiness` | 又一次失败关闭 |

对 `runtime_readiness` 的 `ONLINE_ASR_BLOCKED`，**代码里没有任何 force 开关、环境变量或参数能关掉它**（`production_gates.py` 全文无 `--force`、无豁免分支；`GATES` 没有可选子集）。唯一能绕过它的唯一路径是**不走 `production_gates` 的函数**——即 `produce_video.py --diagnostic`。

### 2.3 `make_content.py` 的 `answer / check / run` 完整流程

**`answer`**（`scripts/make_content.py:103-130`）：
1. `_project(args.project)` → `contentops.paths.resolve_project`，目录不存在抛 `GateError("PROJECT_MISSING")`（`:42-51`）。
2. `_answers_from_args`：非交互且缺必填 flag 抛 `GateError("NON_INTERACTIVE_GATE")`（`:54-63, 66-100`）。
3. `gates.write_intent(...)`（`:106-120`）→ 写 `receipts/production-intent.json`。
4. `gates.apply_project_config(...)`（`:121`）→ 追加 `account_slug`、`motion.backend`、`bgm_library` 块（`production_gates.py:182-262`）。
5. `gates.ensure_inputs(...)`（`:124`）→ 生成 `00_brief/evidence-pack.json` 与 `sources/source-refs.json`（`production_gates.py:770-888`）。
6. 返回 0，输出 `INTENT_RECORDED`。

**`check`**（`scripts/make_content.py:163-180`）：
- 可选 `--lane L1/L2/L3`（`require_editorial_lane`，`:133-160`；L1 只允许 GRAPHIC_TEXT）。
- `gates.check(project)` → `report`。
- `--visual-advice` 额外跑 `storyboard_advice`（`:169-178`）。
- **退出码：`0 if report["ok"] else 4`**（`:180`）。对视频账号项目，因 B → `ok=False` → **恒 4**。

**`run`**（`scripts/make_content.py:301-396`）：
1. `gates.ensure_inputs` → `gates.require(project)`（`:305-306`）→ 任一失败抛 `GateError`。
2. `graphic = gates._is_graphic_line(project)`（`:311`）。
3. `--dry-run`：输出 `PREFLIGHT_PASS_DRY_RUN` 返回 0（`:316-318`）。
4. `graphic` → `_produce_graphic`（`:319-320`，`:216-276`）。
5. 非 graphic → `import produce_video`，按 intent 的 `narration` 决定 `narration_provider`（`minimax-clone`/`sapi`/否则 `NARRATION_INVALID`），按 `avatar_intro/outro` 决定 H3 证明（`:322-362`），然后 **`produce_video.produce(project, **kwargs)`**（`:363`）。
6. 异常处理：
   - `gates.GateError` → `{"state":"BLOCKED","code":exc.code,…}`，**return `BLOCKED_EXIT = 4`**（`:38, 364-368`）。
   - 其他 `Exception`（`M5Blocked`、`DirtyCheckoutError` 等）→ `{"state":"BLOCKED","failure_type":…}`，**return 4**（`:369-373`）。
7. 成功后写 `receipts/make-content.json`，`return 0 if result["state"] == expected_state else 1`（视频 `expected_state = "QC_PASSED"`，`:395-396`）。

**“run 在什么条件下抛 exit code 4 / 其他码”结论表**：

| 退出码 | 触发条件 | 位置 |
|---|---|---|
| `4` | `gates.require()` 抛 `PRODUCTION_GATES_BLOCKED`（对账号项目含 `ONLINE_ASR_BLOCKED`） | `make_content.py:305-306, 364-368`；`production_gates.py:1162-1168` |
| `4` | 任何生产期异常（`M5Blocked`/`DirtyCheckoutError`/`NARRATION_CHOICE_STALE`/`AVATAR_CONFIRMATION_REQUIRED`） | `make_content.py:369-373, 313-315, 353-360` |
| `4` | `cmd_answer` 的 `PROJECT_MISSING` / 非交互缺参 / `ACCOUNT_CONFLICT` | `make_content.py:48-51, 54-63, 454-456`；`production_gates.py:204-206` |
| `1` | 生产者返回成功但 `result["state"] != desired`（视频非 `QC_PASSED`） | `make_content.py:395-396` |
| `0` | `--dry-run` 且 preflight 通过（**实际账号项目不可达**） | `make_content.py:316-318` |
| `2` | argparse 用法错误 | `make_content.py:399-440` |

**结论（任务 1 明确回答）**：`make_content.py run --mode STRICT` 对标准账号生产**100% 走不通**，而且不是在 `produce_video` 里失败，而是在 `cmd_run` 第 306 行 `gates.require()` 就抛 `PRODUCTION_GATES_BLOCKED`，`gates` 失败列表唯一是 `runtime_readiness`，detail 以 `ONLINE_ASR_BLOCKED` 开头。**注意**：`make_content.py` 没有 `--diagnostic` 参数（`build_parser`，`:399-440`），所以用户/Agent 无法通过 `make_content` 的 flag 降级，只能手动改 cmd。

### 2.4 同一条链在 `produce_video.py` 里的兄弟实现（非 `produce()` 调用时）

`produce_video.main()`（`scripts/produce_video.py:1021-1186`）与 `make_content run` 的 `produce()` 调用不同，它有 4 道自己的门：

| 检查 | 行号 | 行为 |
|---|---|---|
| 非 `--diagnostic` 且 `--mode != STRICT` → 打印 `STRICT_REQUIRED`，exit 4 | `produce_video.py:1101-1108` | 阻止 AUTO/REVIEW 在生产 |
| 非 `--diagnostic` 且无 `receipts/production-intent.json` → `PRODUCTION_INTENT_MISSING`，exit 4 | `produce_video.py:1113-1124` | 阻止绕过 `make_content answer` |
| 有 intent → `production_gates.runtime_readiness(project_path, intent, ROOT)` 不 ok → `PRODUCTION_RUNTIME_NOT_READY`，exit 4 | `produce_video.py:1128-1136` | 对账号项目恒失败（同一 `ONLINE_ASR_BLOCKED`） |
| `--diagnostic` → **以上三道全部跳过** | `produce_video.py:1101, 1113`（两个 `if not args.diagnostic` 包围） | 唯一放行口 |
| 其它异常：`ValueError`/`M5Blocked` → exit 4；`DirtyCheckoutError` → exit 4；其他 → exit 1；成功 `state=="QC_PASSED"` → exit 0，否则 1 | `produce_video.py:1165-1182` | |

`produce()` 内部对合格性仍然有硬检查：`mode == "STRICT"` 时 `copy_review.require_approved(project)`（`:909-914`）；`matches_graded_video` 绑定成片 SHA（`:959-962`）；`m5_transaction.check_final`（`:964-967`）；`judge_technical_qc`（`:968-976`）；`current_quality_evidence`（`:979-982`）。这些与 `ONLINE_ASR_BLOCKED` 是两个独立层：**ASR 阻断的是 preflight 门；QC/identity/review 阻断的是产出层。**

---

## 3. 现在仓库里能真正跑出视频的路径清单（任务 1 续）

### 3.1 路径总表

| # | 入口/命令 | 是否过 `production_gates` | 能出什么 | 关键代码/行号 | 备注 |
|---|---|---|---|---|---|
| 1 | `python scripts/produce_video.py --project <p> --diagnostic --mode AUTO\|REVIEW` | ❌ 绕过（诊断口） | 完整 M5 链 → `final/<slug>.mp4` + `qc-report-*.json` | 绕过关卡：`produce_video.py:1101-1108`（mode 只在非 diagnostic 时强制 STRICT）、`:1113-1136`（intent/readiness 只在非 diagnostic）；调用 `m5_production.build`：`:950` | `AUTO` 会自动从 brief 起草并桥接 script/claims：`_prepare_brief_inputs` `produce_video.py:434-571`、`:509-558`（`contentops.script.build/write` → `m5_bridge.build/write`） |
| 2 | `python scripts/produce_video.py --account <dna> --topic <t> --mode AUTO --diagnostic` | ❌ | 同上，项目由 `raw_video_inputs.prepare_raw_project` 新建 | `produce_video.py:1089-1097`；参数定义 `:1025-1030` | 需要 `--diagnostic` 才允许 `AUTO` |
| 3 | `python scripts/m5_production.py <project> [--skip-compose] [--narration-provider sapi] [--rerender-shot <id>]` | ❌（**完全不过**） | M5 全链 / 只跑各阶段到 QC | `scripts/m5_production.py:507-620`（main 无 gate 调用）；`build` `:459-504`（仅 `project.is_dir()` + checkout guard + 事务锁） | 仍需项目内已有 `script/script.json`、`sources/assets.json`、`script/claims.json` 才可能过 `stage_script`（见 §4）；`--skip-compose` 可做无渲染的 stage dry-run（`:518`） |
| 4 | `python scripts/run_v1.py <project> [--engine easel\|fallback]` | ❌（legacy/diagnostic） | `easel`：V1 storyboard 读 `script/master.md` 经上游 TTS（edge-tts）+ Easel；`fallback`：ffmpeg 确定性渲染 | `scripts/run_v1.py:4-26`（docstring）；`run_easel` `:275-311`；`resolve_production_runtime` `:258-268` | docstring 明说 “Legacy / diagnostic V1 orchestrator … Production never reads DEFAULT_SCRIPT_LINES” |
| 5 | `python scripts/assemble_easel.py <project>` | ❌（只做合成） | 仅合成：读 `script/storyboard.json` → 上游 `assemble.py` + 自烧字幕 | `scripts/assemble_easel.py:549-556`（缺 storyboard 即 `BLOCKED`）；`:744-748`（调用上游）；`:622-660`（去字幕副本）；`:815-…`（atomic promote） | 需要 `script/storyboard.json` 已存在（由 `stage_storyboard` 或手写） |
| 6 | 各渲染器单独脚本：`scripts/animation_render.py --render --backend remotion\|manim\|motion-canvas` | ❌ | 4–8 s 静音动效子片 MP4（`assets/generated/…` 或 `generated/remotion/…`） | `scripts/animation_render.py:44-45`（`extensions/animation-remotion` + `remotion-cli.js`）、`:990`（`node … render`）、`:1054`（`"engine":"remotion"`）；`m5_motion_stage.py:644-646`（stage 调 `animation_render.py --render --backend <shot_backend>`） | 子片必须再注册进 `sources/assets.json` 才能进 storyboard |
| 7 | `scripts/huashu_motion_backend.py` / `huashu_motion_adapter.py` | ❌ | Huashu 动效子片/auto film | `m5_motion_stage.py:498-523`（`huashu-motion` auto film）、`:622`（`huashu_motion_backend.py` 路径）、`:653-695` | 由 `motion_backend` 预检解析后引用 |
| 8 | `scripts/agent_drive.py plan/run --step …`（driver） | driver 自身有 `_assert_allowed` 但**生产步骤一样被 B 锁死** | 在 `--diagnostic` 之外**不能**产出；`produce-video` 步骤会 exit 4 | `driver.py:141-155`（argv `produce_video.py --mode STRICT`）、`:69-90`（`_assert_allowed`）；`produce_video.py:1128-1136` | 见 §5.1 |

### 3.2 为什么 coding agent 会被逼进这些“旁路”

1. **唯一“正式入口”恒失败**：`make_content run` 在门禁阶段 100% `PRODUCTION_GATES_BLOCKED`（§2），且没有 `--diagnostic`。
2. **文档与 docstring 自己把旁路写成“诊断路径”**：`make_content.py:15-16`（“Directly running produce_video.py or m5_production.py remains a diagnostic path”）、`produce_video.py:12-16`、`ADR-021`（`docs/adr/ADR-021-stable-production-gates.md:61-62, 78-80, 94-97`：直接调用仍“not gate-checked…ADR does not claim that gap is closed”）、`MOTION-WORKFLOW-SPEC.md:104-108`（直接列 `m5_production.py`、`qc_video.py` 为运行命令）。
3. **drive 步骤指向的也是失败入口**：`driver.py:149-150` 写死 `produce_video.py --mode STRICT`（无 `--diagnostic`），而 `produce_video.py:1128-1136` 对账号项目必挂。Agent 读完 plan 后只会得到 `BLOCKED`，下一步自然是去 `--diagnostic` 或 `m5_production.py`。
4. **能跑通的部分都在旁路**：`m5_production.build()` 没有任何 `production_gates` import；`--skip-compose` 可以跳过全部合成，只跑 stages。`produce()` 里 STRICT 的 copy_review 门也可由 `--mode AUTO`（需 `--diagnostic`）绕开（`:909-914` 仅在 `mode == "STRICT"` 触发）。
5. **反向激励**：`runtime_readiness` 的 `ONLINE_ASR_BLOCKED` 是“有 account_slug 就挂”，所以**不写账号**反而让 `check` 少挂一项（但 `account` 门禁又会挂，`make_content check` 仍 4）。Agent 试图“把项目做绿”时会发现唯一有效操作是**删掉 `account_slug`**——而这只换来 `account` 门禁失败 + `style_audio` DNA 缺失，不是解。

---

## 4. M5 生产数据流与镜头模型诊断（任务 2）

### 4.1 `build_locked` 的完整 stage 顺序与依赖

`src/contentops/workflow/m5_pipeline.py:539-847`，按执行顺序：

| # | stage 名（`run_stage` 名） | 位置 | 输入/依赖 | 产出/回执 |
|---|---|---|---|---|
| 0 | `_resolve_narration_defaults` / `effective_narration_provider`（非 stage，是前置解析） | `m5_pipeline.py:573-577, 71-84` | `project.yaml`（`narration.provider`）、`account_slug` DNA、`intent` | `provider` 默认 `sapi`（`:84`） |
| 0b | `require_pronunciation_review`（已有 script.json 时） | `:580-583` | 现有 `script/script.json` + provider | 拒绝未审比 |
| 0c | `enforce_bookend_opt_out`（两次） | `:585-600` | `project.yaml`/DNA 的 `digital_presenter` 与 `avatar_use_decision` | 拒绝隐式启用/禁用 bookends |
| 0d | `user_assets`（仅 `assets_dir`） | `:602-615` | `--assets` 目录 | `receipts/user-assets-import.json`；`state=IMPORTED_LOCAL_PREVIEW_ONLY`、`evidence_capable=false` |
| 1 | `preflight`（`stage_preflight`；`skip_compose` 跳过） | `:619-624` | 项目 + `repo_root` | `receipts/m5-preflight.json`（`m5_preflight.py:146-163`） |
| 2 | `copy_review.require_if_brief_driven`（`require_copy_review=True`） | `:669-674` | brief 驱动项目的 copy 指纹 | 抛 `M5Blocked("copy review: …")` |
| 3 | `bundle` | `:676`、`:681-682` | `m5_bundle_stage.stage_bundle` | 非空 blockers → `M5Blocked`（#253 评论引用 `m5_bundle_stage.py:67`） |
| 3b | `production_gates.ensure_source_refs` | `:678-680` | `project.yaml source_refs` | `sources/source-refs.json` |
| 4 | `sources` | `:683-684` | `m5_source_stages.stage_sources` | `stages["sources"]["count"]` |
| 5 | `media_use` | `:685-690` | `media_use_adapter`（默认 disabled/无 runtime lock 阻断） | `stages["media_use"]` |
| 6 | `bgm_library` | `:691-704` | `config/media/bgm-library.json`（5 首元数据；本机音频目录不存在，见 #437/#556 D09） | `stages["bgm_library"]` |
| 7 | `claims` | `:705-707` | `sources` artifacts | `ClaimLedger` |
| 7b | `_load_script(project)`（读 `script/script.json`） | `:708`、`:241-246` | **要求文件已存在** | `script_payload`（当前未被后续使用，见 `:712` 传入 `stage_script` 会再读） |
| 8 | `assets` | `:709-711` | `m5_asset_stage.stage_assets` + `media["assets"]` | 资产清单 dict |
| 9 | `script`（`stage_script`） | `:712-714` | `claims["ledger"]`、`assets`、`script/script.json` | `receipts/script-check.json` + `script/master.md`（见 §4.2） |
| 10 | `narration` | `:717-723` | `script/script.json`、provider、默认 voice/model（`speech-2.8-hd`） | `receipts/narration.json`；引擎 `windows_sapi` / `minimax_speech` / `existing` |
| 10b | `narration_timeline`（`validate_storyboard_inputs`） | `:724-726` | script + narration | 校验失败即 `NARRATION_ALIGNMENT_INVALID` |
| 11 | `bgm_library_mix`（仅 `bgm_library.state == OK`） | `:732-745` | narration + 曲目 | `gain_db`、`measured_margin_db` |
| 12 | `asr_backcheck`（`skip_compose` 时为 `NOT_RUN`） | `:748-759` | narration audio + script | `receipts/asr-backcheck.json` |
| 13 | `motion` | `:760-767` | `motion_backend` 预检记录 + script + narration + `rerender_shots` | `receipts/motion-stage.json`；可能改 `assets` |
| 14 | `subtitles` | `:768-770` | script + narration | `assets/captions/default.srt`（路径来自 storyboard 引用） |
| 15 | `storyboard` | `:775-782` | script + narration + subtitles + assets + `media_audio` | `script/storyboard.json` |
| 16 | `avatar`（仅 `avatar_provider`，目前只有 `minimax-h3`） | `:784-821` | DNA digital_presenter + 确认/沉默决定 | `receipts/avatar-bookends.json`；未 READY → `M5Blocked` |
| 17 | `compose` → `qc` → `visual_qc` → `human_review_package`（`_complete_video_run`） | `:829-830`、`m5_finalize.py:17-93` | storyboard + 事务锁 | `receipts/compose.json`、`qc-report-*.json`、`visual-gate.json`、review 包 |
| 18 | 写 `receipts/m5-run.json` | `:832-847` | 以上全部 | `production_ready: false`, `human_review: PENDING_FOUNDER_REVIEW` |

**与 ADR-007 的偏差**：ADR-007 记的序列是 `sources → assets → claims → script → narration → subtitles → storyboard → compose → QC → review`（`docs/adr/ADR-007-m5-evidence-production-chain.md:33-34`）；代码实际多了 `preflight、bundle、media_use、bgm_library、asr_backcheck、motion、avatar`，且顺序是 `claims → assets → script`（不是 `assets → claims`）。→ 变更回流第 6 项。

### 4.2 `stage_script` 实际做什么；文案到底从哪里来

**`stage_script` 只做校验 + 写 markdown，不创作文案**：`src/contentops/workflow/m5_script_stage.py:16-97`：
- `script = load_script(project)` → 读 `script/script.json`（`m5_pipeline.py:241-246`）。
- 重复 id 拒绝（`:29-31`）。
- `cited = {line.claim}`；`unknown = cited - ledger` → 拒绝（`:33-36`）；`ledger.require_used(cited)` → 未使用的 claim 也拒绝（`:37-39`）。
- 每行必须有 `asset_id` 且资产在 `sources/assets.json` 中存在、文件在盘（`:40-48`）。
- `require_authored_shots(script, assets, project, repo_root)`（`:49-54`，来自 `workflow.visual_route`）。
- 写 `receipts/script-check.json`（`:55-62`）。
- 写 `script/master.md` 或 `receipts/m5-reviewed-copy.md`（按是否存在 `receipts/shared-copy-video.json`，`:64-96`），每行表格含旁白/字幕/事实来源链接/素材路径。

**所以“文案从哪里来”**（按真实写入 `script/script.json` 的代码）：

| 写入者 | 位置 | 输入 | 写什么 |
|---|---|---|---|
| `contentops.script.m5_bridge.write` | `src/contentops/script/m5_bridge.py:474-508` | `build()` 结果（`beats`/`lines.json` + `claim-map.json` + 权限 + asset-map） | `script/script.json`（`:479`）、`script/claims.json`（`:480`）、`sources/source-refs.json`（`:481`）、`receipts/brief-to-m5.json`（`:489-507`） |
| `scripts/brief_to_m5.py` | `scripts/brief_to_m5.py:37-69`（`write(result, project)` `:69`） | `m5_bridge.build` | 同上（CLI 入口） |
| `produce_video._prepare_brief_inputs` | `scripts/produce_video.py:434-571` | `00_brief/brief.json` + `evidence-pack.json` | 先 `contentops.script.build/write`（`:509, 540-543` → 写 `script/lines.json`、`script/claim-map.json`、`script/storyboard.json`、`script/master.md`，见 `src/contentops/script/draft.py:5, 614, 646`），再 `raw_video_inputs.prepare_m5_contracts`（`:549-554`），再 `m5_bridge.build/write`（`:555-558`） |
| 人工写/外部项目脚本 | 例：`projects/e2e-huashu-six-templates/scripts/build_and_render.py:186` | 手写 | 直接写 `script/script.json` |

**桥接规则（来自 `m5_bridge.build`）**：`m5_lines` 每条 `{id(placement_id), narration(text), caption, claim(仅当在 ledger 中), asset_id}`（`m5_bridge.py:395-424`）；`caption_zh`/`caption_en` 需成对或用 `caption_exception`，否则 `SCRIPT_CUE_REVIEW_BLOCKED`（`:411-423`）；缺 `asset-map` 或权限 → `BRIDGE_BLOCKED`（`:426-440`）；`visual_shots` 若 `lines_doc` 有 explicit visual plan 则写入（`:445-452`）。**default 的 `script/lines.json` 永远是 `beats`（一句一 beat）→ 桥接后也是“一句一 visual shot”，这就是翻页感的源头之一。**

### 4.3 `m5_storyboard_stage` 镜头切分、硬编码值与“翻页感”成因

**切分与对齐**：
- `planned_visual_slots(script, narration)`（`m5_storyboard_stage.py:180-203`）：若无 `script["visual_shots"]`，按 `script["lines"]` **每行一个 placement**、`duration_weight=1.0`（`:197-199`）；有 `visual_shots` 则按 `shot_id/segment_id/duration_weight`（`:192-196`）。
- `align_shots_to_narration`（`:116-177`）：把 `narration["lines"]` 的实测区间作为语义 span（`_measured_lines` `:12-74`，要求每句有 `start/end`）；每 span 内按 `duration_weight` 归一化切分（`:139-174`），内部边界按比例；首 placement 吃 lead-in、末 placement 吃 tail（`:166-169`）；毫秒级坍缩即 `NARRATION_ALIGNMENT_INVALID`（`:164-165`）。**也就是说：视觉切换的边界就是旁白句子的边界——句长 3–8 秒，切换次数 = 句子数。**
- `build_shots`（`src/contentops/media/storyboard_adapter.py:97-259`）：每个 segment 若无 explicit visual_shots，就**合成一条** placement（`:180-196`），`asset_id` 取 `line.asset_id`，`visual_role` 默认 `"explain"`，然后：
  - `if video: shot["video"]=reference; shot["image"]=reference; shot["motion"]="static"`（`:251-254`）
  - `else: shot["image"]=reference; shot["motion"]="static"`（`:255-257`）
- stage 写出的 storyboard（`m5_storyboard_stage.py:328-344`）：

| 字段 | 硬编码值 | 行号 |
|---|---|---|
| `size` | `(config.get("target") or {}).get("resolution", "1080x1920")` | `:321` |
| `image_motion` | **`"static"`** | `:330` |
| `pad_mode` | **`"trim"`** | `:331` |
| `engine` | **`"easel"`**（整集合成器硬编码） | `:336` |
| `subtitle` | `…/assets/captions/default.srt` | `:335` |
| `narration` | `…/assets/voice/narration.wav` | `:334` |
| 转场 | **无此字段**（`storyboard` 字典无 transition 键；shot 字典也无 transition 键，见 `storyboard_adapter.py:235-258`） | — |
| `shots[].motion` | **`"static"`** | `storyboard_adapter.py:254, 257` |

**为什么单句配一张静帧就造成翻页感**（代码级因果链）：
1. 旁白由 `stage_narration` 按句合成（`m5_narration_stage.py:428-442`，SAPI 引擎 `windows_sapi`），`m5_production.SILENCE_SECONDS = 0.28`（`scripts/m5_production.py:61`）逐句等长静音拼接 → 每句时长 ≈ 句长 + 0.28 s；
2. `align_shots_to_narration` 把每个 placement 的起止对齐到句边界（`m5_storyboard_stage.py:139-174`）→ 一句 = 一个镜头；
3. 每个 shot 只有一张 `image`，`motion="static"`（`storyboard_adapter.py:255-257`）；顶层 `image_motion="static"`（`:330`）→ 上游 Easel 只做“按 duration 显示静态图”；
4. `pad_mode="trim"`（`:331`）→ 不做缩放/平移/填充；
5. 无 transition 字段 → 句间切换是**硬切**（上游 `assemble.py` 的默认行为）；
6. 只有 `script["visual_shots"]` 显式声明、或 `motion` 后端产出 `generated` 子片替代 `asset_id`，才能在一个句子里放多个 placement 或动效（`m5_storyboard_stage.py:266-297` 把 `motion_assets[line.id]` 换成 generated 资产；`storyboard_adapter.py:168-196` 用 weights 切分同一 segment）。否则默认就是“一句话一张静止图硬切”。
7. 叠加：默认旁白 SAPI（`m5_pipeline.py:84`），默认 `media_use`/`bgm_library` 关闭 → 无 BGM/SFX（#556 D09）。“翻页 + AI 味”都是默认路径的直接产物，而非偶发。

### 4.4 `assemble_easel.py` 与 `m5_compose_stage.py`

**`m5_compose_stage.stage_compose`**（`src/contentops/workflow/m5_compose_stage.py:24-101`）：
- 先把旧 `final/<slug>.mp4` 复制为 `final/<slug>-before-avatar-refresh.mp4`（仅当不存在时，一次性；`:34-37`）。
- `result = compose()`（`:38`）。
- 对 `status == OK` 的**身份校验**（`:41-64`）：`compose_attempt` 必备且 `run_id` 为 32 hex、`returncode==0`、`upstream_output_state=="CURRENT_ATTEMPT_FILE"`、`promotion=="PROMOTED"`、`storyboard_sha256/render_plan_sha256/upstream_video_sha256/output_sha256` 全为 64 hex、非链接、`sha256(storyboard)==storyboard_sha256`、`sha256(final)==output_sha256`；不满足 ⇒ `M5_COMPOSE_ATTEMPT_IDENTITY_REQUIRED`（`:62-64`）。
- 写 `receipts/compose.json`（`:84-98`）；非 OK 抛 `blocked_error("compose: …")`（`:99-100`）。

**`assemble_easel.py`（适配器，不是上游补丁）**：
- 文件头说明 Windows 字幕路径 bug 与“去字幕副本 + 单独烧字幕”方案：`scripts/assemble_easel.py:1-26`。
- 上游脚本解析：`_upstream_assemble`（`:55-80`）走 `contentops.easel.skill_paths.resolve_skill_dir(..., "auto-short-video", layout=…)`，生产默认 `resolve_easel(live=False)`；`--workbench-runtime` 走 `resolve_easel_workbench()`（`:64-72`）。**没有第二个合成器选项**。
- 输入：项目 `script/storyboard.json`（`_run_impl` `:552-556`），可 `candidate_storyboard` 覆盖（`:571-572`）。
- 字幕处理：要求 `storyboard.subtitle` 为 `.srt`/`.ass`（除非 `--sub-*` 覆盖，`:575-603`）；复制一份**去掉 `subtitle` 和每 shot `caption`** 的 `no_sub`（`:605-621`）——因为上游 `assemble.py` 会在 `caption` 存在时自动生成字幕（`:607-610` 注释）；`srt` 走自研 `_srt_to_ass`（`:216-299`，ASS 计时用厘秒 `:223-226`，字体默认 `Noto Sans CJK SC` `:52`，`WrapStyle 2` 禁用 libass 自动换行 `:263`），`ass` 直接用（`:701-705`）；字幕在**后续独立 ffmpeg pass** 烧录（由 `subtitle_burn_evidence` 字段体现，`m5_compose_stage.py:88`）。
- BGM：`storyboard.bgm` / `bgm_volume`（`m5_storyboard_stage.py:346-360`）；若 `bgm` 存在，`_looped_bgm_span` 验证循环覆盖画面（`assemble_easel.py:785-804`）；`v0.3.0` 原生尾混路径 `_needs_native_tail_mix`（`:372-378`）
 + `_mix_native_tail`（`:399-505`，sidechain ducking，含 EOF 容忍与 coverage 校验 `:419-433, 465-469`）。
- 转场：**无**。subtitle 烧录 pass 与上游 render 只接受 `no_sub` 的 shots/duration/image/video；无 transition 参数。
- 封面：**不在此路径**。`assemble_easel` 只产 `final/<name>.mp4`（`:815-816` 附近 `out_mp4 = final_dir / f"{out_name}.mp4"`）；封面属于交付包（#199/#556 D10 记“无封面”）。
- 调用上游：`hidden_run([python_executable(), str(upstream_assemble), "assemble", "--storyboard", tmp_sb, "-o", upstream_out], cwd=ROOT, timeout=1800)`（`:744-748`）；工作目录在 `<easel_dir>/outputs/<project>/run-<run_id>-*`（`:723-739`）；输出必须存在且非链接（`:762-768`）。
- 提升：`_promote_render`（`:518-547`）完整解码校验通过后 `os.replace`；失败时旧 final 不动；重试时用 `_replace_verified_mix`（`:505-`）。

**局部镜头修改如何触发全片重来**：
1. 改 `script/script.json` 任一字节 → `script_sha256` 变 → `stage_storyboard` 检查 `motion_data.get("script_sha256") != expected_script_sha` → “re-render motion”（`m5_storyboard_stage.py:243-250`）；
2. `planned_visual_slots` 重算带 time stamps 的 slots → `timeline_sha256` 变 → 同一检查 `narration_timeline_sha256`（`:249-250, 226-227`）；
3. storyboard 重写 → `m5_compose_stage` 身份检查要求 `storyboard_sha256` 与 compose attempt 一致（`m5_compose_stage.py:57`）→ 旧 compose 失效；
4. `assemble_easel` 每次调用都是**一次性上游 `assemble.py assemble --storyboard tmp_sb -o …`**（`:744-748`），上游按整张 storyboard 全量合成，不认“只改第 N 镜”；
5. `m5_finalize.complete_video_run` 每次重跑 `qc → visual_qc → quality_evidence → review`（`m5_finalize.py:37-92`），并且 `check_final` 绑定新 final 的 sha；
6. 唯一粒度化的是**动效子片渲染缓存**：`rerender_shots`（`m5_motion_stage.py:598-616`）只对本 placement 绕过缓存，但 `produce_video.py:1035-1036` 的 help 明说“then recompose and QC”——即仍全片重合成。

**事务恢复机制（`m5_transaction.py`）管什么**：
- `_protected(slugs)`：`receipts/produce-video.json`、`human-review.json`、`compose.json`、`m5-run.json`、`visual-gate.json`、`visual-qc.json`、contact sheet、`qc-report*.json`、`final/<slug>.mp4` 等当前交付态文件的快照与回滚清单（`:126-148`）。
- `production(project, slugs=…)` 上下文（`:245-289`）：获取项目级锁，把受保护文件快照进 `work/video-transactions/<…>` 日志；成功则 `_finish` 提交，失败则 `_rollback` 恢复旧成片/回执。
- `packaging`（`:291-300`）、`motion_import`（`:302-314`）、`quality`（`:316-368`）各自的范围锁与快照。
- `final_identity`（`:382-427`）与 `check_final`（`:429-`）：把 final 的 sha 与 storyboard/compose/avatar 等绑定成 identity，后续任何不匹配都拒。
- `production()` 只保护“上一版”。注意：它不负责分阶段续跑/增量缓存——每个 stage 每次 `build_locked` 都会重新跑（除 `motion` 的 clip 缓存）。

---

## 5. 工作台与驱动现状精确清单（任务 3）

### 5.1 `src/contentops/easel/driver.py` 全部 Step

`_steps(project, fmt, project_dir)`（`driver.py:110-208`）。VIDEO 的步骤表：

| `step.id` | `label` | `argv` | `authority` | `requires`（依赖） | `receipts` | 行号 |
|---|---|---|---|---|---|---|
| `host-status` | Report the guarded host state | `("python","scripts/easel_host.py","status")` | `READ` | `()` | `()` | `:115-122` |
| `preflight-gates` | Check the production gates before producing | `("python","scripts/make_content.py","check","--project",project)` | `READ` | `()` | `()`（不写 receipt；`next_step` 会跳过） | `:132-140` |
| `produce-video` | Run the evidence-first M5 chain | `("python","scripts/produce_video.py","--project",project,"--mode","STRICT")` | `PRODUCE` | `()`（host 非依赖） | `receipts/m5-run.json`、`receipts/bundle-handoff-video.json` | `:141-155` |
| `qc-video` | Run QC on the rendered video | `("python","scripts/qc_video.py",project,"--video",f"{slug}.mp4")` | `READ` | `("produce-video",)` | `receipts/qc-report-{slug}.json` | `:156-171` |
| `human-review` | A named person reviews and signs the artifact | `()` | `HUMAN_ONLY` | `(上一步 id,)` = `qc-video` | `()` | `:200-207` |

GRAPHIC_TEXT 的步骤表：

| `step.id` | `argv` | `authority` | `requires` | `receipts` | 行号 |
|---|---|---|---|---|---|
| `host-status` | 同上 | `READ` | — | — | `:115-122` |
| `preflight-gates` | `make_content.py check --project …` | `READ` | `()` | `()` | `:175-182` |
| `produce-graphic` | `("python","scripts/graphic_package.py","--project",project,"--handoff",…/bundle-handoff-graphic_text.json,"--input",…/graphic-input.json)` | `PRODUCE` | `()` | `receipts/graphic-package.json` | `:184-195` |
| `human-review` | `()` | `HUMAN_ONLY` | `(produce-graphic,)` | `()` | `:200-207` |

**关键事实**：
- driver 调用的是 **`produce_video.py --mode STRICT`**（`:149-150`），**不是** `make_content.py run`。`preflight-gates` 只做 `make_content.py check`（只读、且不写 receipt，`:129-131`），是展示用，不是拦截器；真正拦截在 `produce_video.main()`（`produce_video.py:1113-1136`）。
- `_assert_allowed`（`:69-90`）：`FORBIDDEN_TOKENS`（`publish/login/credential/token/install/…`，`:35-38`）命中即 `STEP_NOT_ALLOWED`；`PRODUCE` 且含 `produce_video.py` 时必须 `--mode STRICT`，否则 `STRICT_REQUIRED`（`:79-90`）。→ 想要 `--diagnostic` 的预览步，当前 driver **会拒绝**（它只看 `--mode` 值，不看 `--diagnostic`，但 plan 里没有这个 step）。
- `_project_slug`（`:93-107`）：取 `project.yaml id:` 作为 M5 输出名，和 `stage_compose` 的 `slug` 一致。
- `detect_hosts`（`:64-66`）：只查 `claude/codex/opencode` 是否在 PATH。

**这意味着**：Agent 按 driver plan 走 `preflight-gates → produce-video` 时，`produce-video` 必然 `PRODUCTION_RUNTIME_NOT_READY`（若项目有 intent）或 `PRODUCTION_INTENT_MISSING`（若无）——driver 无法完成 VIDEO 生产。

### 5.2 `src/contentops/easel/host.py` 的 `HOST_BLOCKED` 触发条件

`host_status(root, verify_bytes, verifier, tree)`（`host.py:282-350`）：

| blocker | 触发条件 | 行号 |
|---|---|---|
| `HOST_TREE_LINKED` | 给定 `tree` 为 linklike | `:295` |
| `HOST_TREE_*` / `HOST_PIN_MISSING` / `HOST_LOCK_MISMATCH` | `_active_tree(root)` 解析失败（`pins` 缺失/锁不一致/路径逃逸/重叠） | `:134-186` |
| `HOST_APP_MISSING` | `<runtime_tree>/web/app.py` 不存在 | `:298-301` |
| `HOST_CLI_MISSING` | `<runtime_tree>/easel/cli.py` 不存在 | `:302-303` |
| `HOST_PIN_MISSING` | lock 无 tag/commit | `:304-306` |
| `HOST_DEPENDENCY_MISSING:<module>` | `HOST_IMPORT_MODULES = ("fastapi","uvicorn","pydantic","sse_starlette")` 任一 `find_spec` 为 None | 常量 `:42`；循环 `:312-314` |
| `HOST_FRONTEND_<status>` | `tree is not None`（workbench）时 `verify_frontend_build` 非 `VERIFIED` | `:318-330` |
| `HOST_BYTES_<state>` | `verify_bytes=True` 且 `verify_runtime_bytes` 非 `VERIFIED` | `:331-334` |
| 状态行 | `"state": "HOST_BLOCKED" if blockers else "HOST_READY"` | `:338` |
| `mutations` | `"OFFLINE_DRAFTS_ONLY"`（workbench tree）否则 `"DENIED"` | `:349` |

`sse_starlette` 的精确行号是 **`src/contentops/easel/host.py:42`**（在元组里的第 4 项）。
注释明说：曾因只检查 fastapi/uvicorn 而 `HOST_READY` 是假通过，因为 `web/app.py` 无法 import（`sse_starlette` 缺失），见 `:307-311`。
`_workbench_pin`（`:187-204`）读取 `runtime/easel-workbench-overlay.json`；`verify_runtime_bytes`（`:222-278`）比对 `runtime/easel-pins.json` 的引擎树与 overlay 记录。

### 5.3 `scripts/easel_host.py` 的 `--offline-tasks-only` 与完整 host

| 模式 | 命令 | 走什么 | 结果 |
|---|---|---|---|
| 完整 host（默认） | `easel_host.py status` / `serve [--port]` | `host_status(ROOT, verify_bytes=args.verify_bytes, tree=None)` → 需要 `.runtime/easel-v030/web/app.py` + 4 依赖 + pin（`:126-135`） | `HOST_BLOCKED` 时 exit 4（`:129`）；`serve` 先走 `serve()`（`:135`） |
| workbench | `--workbench` | `_workbench_tree()` 读 `runtime/easel-workbench-overlay.json` 的 `instance`（`:46-71`）；无则 `WORKBENCH_ABSENT` exit 4（`:120-124`）；有则 `host_status(..., tree=tree)`，叠 frontend build 与 bytes 校验 | 同上 |
| 离线面板 | `--offline-tasks-only` | `offline_task_host_status()`（不 import Easel）或不带 `--workbench` 时 `serve_offline_tasks(ROOT, port=…)`；默认端口 `DEFAULT_OFFLINE_TASK_PORT`（`:98-99, 101-114`） | 只起 `/contentops/offline-task` 面板；`state=="HOST_READY"` 才 exit 0（`:105`） |
| 互斥 | `--offline-tasks-only` 与 `--workbench` 不能同用 | `parser.error`（`:95-96`） | 用法错误 |

**区别要点**：`--offline-tasks-only` **不探测也不 import 上游 Easel**（`easel_host.py:91-92` help：“serve only the ContentOps offline panel/API, without importing Easel”），所以不受 `HOST_DEPENDENCY_MISSING:sse_starlette` 等上游依赖约束；完整 host 与 `--workbench` 都受。

### 5.4 `offline_task.py` 能产什么；为什么说“不是真工作台”

`src/contentops/easel/offline_task.py`：
- 模块 docstring（`:1-7`）：“Deterministic, offline-only Easel draft scaffold executor… does not call an Agent, model, gateway, network, shell, or the upstream workbench. It writes a clearly labelled scaffold and a project-local receipt…”。
- `run_offline_draft_task(repo_root, account, project_slug, …, executor="scaffold")`（`:536-…`）：
  - `executor` 只允许 `"scaffold"` / `"evidence"`（`:545`）；
  - scaffold：`_render_scaffold(run_id, account, brief, dna)`（`:475-505`），输出含 HTML 注释 `<!-- OFFLINE_SCAFFOLD_ONLY: no model, gateway, or Agent was called. -->`（`:487`）；
  - evidence：仅当 `before["brief"/"evidence"/"bundle"]` 全部 READY 时，调用 `contentops.script.draft.build`（`:653-694`），产物是 `<!-- OFFLINE_EVIDENCE_DRAFT: no Easel Agent or model was called. -->`（`:676`）+ `drafts/easel-offline-<task_id>.artifacts.json`（`schema contentops.easel-offline-draft-artifacts/v1`，`:684, 728`）；
  - 产物落 `drafts/easel-offline-<task_id>.md`（`:631, 694-748`）；回执绑定 task/project/account（`:709-748`）；幂等键 + 文件锁（`:26, 159-198, 577-628`）；
  - 只读辅助：`list_account_projects`（`:115-141`）、`list_profile_summaries`（`:279-322`）、`read_profile_detail`（`:323-335`）、`project_readiness`（`:382-469`）、`_driver_plan_summary`（`:352-380`，只读 driver plan 摘要）、`read_offline_task_receipt/draft/artifacts`（`:831-960`）。
- **为什么不是真工作台**：
  1. 不调用上游 Easel workbench（docstring `:1-7`）；也不 import FastAPI 的 app；
  2. 不调用任何 Agent/模型/网关/网络/shell（`:1-7`）；
  3. 只写 `drafts/*.md` 与回执，不写 `script/script.json`，不触发 `stage_*`、`compose`、`qc`（产物路径仅 `drafts/`、`receipts/`，`:631, 728`）→ 它**不是生产驱动**；
  4. 它的前置是 `project.yaml` 必须有 `account_slug` 且 account 匹配（`_require_project_account` `:80-90`），而这又正好落入 §2 的 `ONLINE_ASR_BLOCKED` 死锁；
  5. PRD §17.2 声称 M2 完成时，上线的也只是这个“离线任务 API 一次读回”（`docs/PRD-EASEL-V030-FOUNDATION.md:565`）；而该 PRD 自己的“证据边界”表说“工作台能跑起来：无证据”（`:599`）。

### 5.5 `src/contentops/workflow/motion_backend.py`：当前解析/预检绑定做到什么程度

- `resolve_motion_backend(project, repo_root, config=, intent=, blocked_error=)`（`motion_backend.py:115-190`）：
  - 优先级：**显式 `none`（不可变人工决定） > 项目 `motion.backend` > account DNA > intent**——`:125-127, 166-179`；输入四元组摘要 `inputs_sha256`（`:152-159`）。
  - 值来源：`_motion_backend_token` 规范化（`:23-25`）；`_dna_backend` 读 `config/accounts/<slug>.json` 的 `motion_profile.backend`（`:101-112`；两个账号 DNA 都是 `"huashu-art-motion"`，见 `config/accounts/x-superplay-1024.json:131`、`config/accounts/x-superplay-future-intelligence.json:126`）。
  - 允许集合 = `HUASHU_BACKENDS` ∪ `CLIP_BACKENDS`（`:180-183`）；`HUASHU_BACKENDS=("huashu-art-motion","huashu-motion")`、`CLIP_BACKENDS=("remotion","motion-canvas","manim")`（`src/contentops/media/animation_backend.py:30-32`）。
  - 不支持的 backend 或 Huashu 家族 `DNA` 冲突 → `blocked_error`（`:181-190`）。
- 预检绑定：`load_preflight_backend`（`:193-243`）读 `receipts/m5-preflight.json`（`:19 PREFLIGHT_RECEIPT`），校验 `schema`、无 `problems`、`checks["motion_backend"]` 通过、当前重解析与记录一致（`MOTION_PREFLIGHT_STALE`）；`require_preflight_backend`（`:244-257`）缺失即 `MOTION_PREFLIGHT_REQUIRED`。`stage_motion` 使用 `load_preflight_backend`（`m5_motion_stage.py:335-345`）。
- 预检在哪里跑：`run_preflight` 写 `receipts/m5-preflight.json`（`m5_preflight.py:146-163`），在 `build_locked` 的 `preflight` stage 被调（`m5_pipeline.py:619-624`）。
- **它管的是“动效子片（clip）”，不是“整集合成器”**：
  - 它返回的 `effective_backend` 被 `stage_motion` 消费，决定用 `huashu-motion`/`huashu-art-motion` 生成 short clip、或用 `animation_render.py --render --backend remotion|manim|motion-canvas`（`m5_motion_stage.py:644-646`，`:498-523`）；
  - 生成物通过 `motion_assets[placement_id] → asset_id` 替换某一句的 visual（`m5_storyboard_stage.py:266-297`），**但整集合成器仍是 `"engine": "easel"`（`m5_storyboard_stage.py:336`）和 `assemble_easel._upstream_assemble`（`assemble_easel.py:55-80`）**；
  - **没有 `engine_registry` / `engine_router` / `compositor` / `scene_engine`**：`Glob **/{engine_registry,engine_router,scene_engine,compositor,render_hyperframes}*.py` → 0 命中；`Grep engine_registry|engine_router|compositor` 在 `scripts/` → 仅 3 处注释/文档字符串（`scripts/capture_terminal_evidence.py:443`、`scripts/m45_media_integration.py:989`、`scripts/skill_route.py:7`）。`ADR-023` D1 明确禁止在 #464 裁决前新增这些文件（`docs/adr/ADR-023-compositor-policy.md:55`）。

### 5.6 Remotion / HyperFrames 现存代码与配置（区分“文档提示”与“真实接线”）

| 类别 | 文件 | 起什么作用 | 是否真实 Python 渲染接线 |
|---|---|---|---|
| **真实接线（Remotion）** | `scripts/animation_render.py` | Remotion CLI 渲染：`REMOTION_ROOT = ROOT/"extensions"/"animation-remotion"`（`:44`）、`CLI = …@remotion/cli/remotion-cli.js`（`:45`）、`node … render`（`:990`）、`"engine":"remotion"`（`:1054`）；环境探针（`:179-218`）；输出 `assets/generated/remotion/<asset_id>.mp4`（`:895`） | ✅ 是（子片级） |
| **真实接线（Remotion 元数据/模板）** | `src/contentops/media/animation_backend.py` | `CLIP_BACKENDS`（`:31`）、Remotion 模板表 `annotation/comparison/rag_flow/recording_mark/title_card/technical_3d_explainer`（`:71-91`）、`SHOT_COMPATIBILITY`（`:95-103`）、backend→lock 映射 `remotion → runtime/remotion.lock.json`（`:1138-1143`） | ✅ 是（配置/编排） |
| **配置** | `runtime/remotion.lock.json`、`runtime/remotion-skills-installation.json`、`runtime/manim.lock.json`、`runtime/motion-canvas.lock.json`、`runtime/huashu-motion.lock.json` | 版本/锁 | 配置 |
| **真实接线（HyperFrames 仅“导入”）** | `src/contentops/media/hyperframes_import.py` | “Import an explicit local HyperFrames short visual, never execute HTML here”（`:1-7`）；`VERSION = "0.8.222"`（`:34`）；注册生成的 clip、检查 motion_sample、rights_gate | ⚠️ 只接收**外部已渲染好的本地导出**，不调用 HyperFrames 渲染 |
| **真实接线（外部 handoff 校验）** | `src/contentops/media/motion_handoff.py` | 校验 MotionClone 2.0.0 / HyperFrames 0.8.33 的 handoff 记录（`EXPECTED_RUNTIME` `:35-39`），`ACCEPTED_FOR_REVIEW`，不进入 M5（`:9-12`） | ⚠️ 合同/校验，不是渲染 |
| **文档/提示** | `docs/MOTION-AUTHORING-HYPERFRAMES.md`、`docs/MOTION-AUTHORING-REMOTION.md`、`docs/MOTION-WORKFLOW-SPEC.md` §1（`:15-24`）、`docs/adr/ADR-023-compositor-policy.md`（B1–B11 全部 `NOT_RUN`） | 授权指引 / 评估计划 | ❌ 文档 |
| **技能提示** | 共享 skill store 里的 `hyperframes*`/`remotion*`（宿主 Skill 列表） | 编辑指引 | ❌ 非仓库 Python |
| **仅在归档 PR #238（不在 main）** | `scripts/render_hyperframes.py` 等（`ADR-023:138`） | — | ❌ 被 hold 在 `0bd3fa61` |

**版本不一致**：HyperFrames 在仓库里有 `0.8.222`（`hyperframes_import.py:34`）、`0.8.33`（`motion_handoff.py:38`）、`0.10.46`（`ADR-023:37` 提到的 authoring 文档）等不同数字，均非同一评估基线。

---

## 6. PRD / SPEC 对账（任务 4）

### 6.1 `docs/PRD-EASEL-V030-FOUNDATION.md`

| 章节 | 原文主张 | 行号 | 落地/未落地判断 |
|---|---|---|---|
| §1.1 | “项目已经把 Easel 当‘视频拼接器’用了半年，但它的技能库、账号画像、工作台、Agent、发布通道一件都没进场…把‘先换发动机、再换驾驶舱’写成可验收的需求” | `:40-43` | 目标态：接管完整 Easel |
| §1.3 | 已有决策链：ADR-016 D1（Easel 是生产底座、ContentOps 是治理扩展）、2026-11-12 Owner “跑一套成熟 Easel 当底座并调优”、ADR-022 D1/D4、ADR-012 D3、ADR-014、ADR-015 | `:55-65` | 未重开决策 |
| §2.2 | 未接线：技能库 114 skill 仅发现；Agent 未接线；Gateway 未接线；CLI 从未调用；Workbench 宿主 `HOST_BLOCKED`（缺 fastapi/uvicorn/pydantic/sse_starlette）；发布通道被双重 deny | `:92-101` | 现状 |
| §4.2 三条铁律 | ①底座不得修改上游字节（调优只能进 overlay 14 文件）；②治理层能否决底座；③底座不得自行发布 | `:173-177` | 被 AGENTS 规则 5/6、ADR-016 D2 重申 |
| §4.3 谁调谁 | 治理层→底座：子进程 `hidden_run`；治理层→底座宿主：`host.py` guard 代理；**底座→治理层：不允许** | `:179-185` | 与“底座自己给自己发通行证”相反 |
| §7.4 FR-WB-01..04 | 宿主判据不放宽（bytes+overlay+frontend build）；离线任务 API 语义不变（1 写 3 读，`production_ready:false`）；Agent 真跑禁到有 OS 级隔离；前端构建策略补区间 | `:254-261` | FR-WB-02 只落地了 scaffold/evidence draft（见 §5.4）；FR-WB-03 未松动 |
| §10.1 里程碑 | M0→M4c；M2 退出条件 `host status HOST_READY` + 离线任务 API 一次读回 | `:334-342` | M2 声称完成（见 §17.2） |
| §11 发布分级 | `MANUAL/DRAFT_AUTO/GRAY_AUTO/FULL_AUTO`，不可批量跳档，抖音保持 `UNCONDITIONALLY_REFUSED` | `:376-409` | 与 #253/#199 的“不自动发布”一致 |
| §17.1 待建 ADR | 拟 ADR-023（采纳 v0.3.0）、ADR-024（工作台/Agent 隔离）、ADR-025（发布四档） | `:534-540` | **编号冲突**：真实 `docs/adr/ADR-023-compositor-policy.md` 已被 #464 占用，且其头部记录了编号碰撞（`ADR-023:8-10`） |
| §17.2 M0–M2 | PR-01..PR-08 全部“已完成”；M1 结论“引擎换了，产物一个字节都没变”；M2 `HOST_READY`，前端构建 `tree_sha256 8ab3d814…`，离线任务真实 HTTP 读回 `OFFLINE_DRAFT_ONLY` | `:542-568` | **只能证明“环境当天的状态”**；不证明生产可跑；与 §2 的 `ONLINE_ASR_BLOCKED`（更晚加入）不矛盾——它们根本不在同一层 |
| 附：证据边界 | “工作台能跑起来”“Agent 能安全执行”：无证据；前者 `HOST_BLOCKED`，后者 ADR-022 D4 禁止 | `:590-601` | 与 §17.2 M2 的完成声明有明显张力（同一文档） |

**作者主张与未落地原因**：
- **设计主张**：把 Easel 从“只调 `assemble.py` 一个脚本”升级为“底座 + 治理扩展”的工作台；治理层永远保留否决权；不 fork 上游，只登记 overlay；工作台只做只读 + 一条离线写；“Agent 真跑”等 OS 隔离；平台发布四档，绝不自动跳到 `FULL_AUTO`。
- **未落地原因（代码可证）**：
  1. 只落地了“安全的壳”：host 只读 guard、离线 scaffold 面板（§5.4）；真正可驱动生产的“驾驶舱”从未出现——`driver.py` 仍是固定 argv 的 coding-agent 驱动，且指向死路（§5.1）；
  2. 上游依赖（`sse_starlette` 等）要求单独批准（ADR-016 D6），实现层把它当作 `HOST_BLOCKED` 的充分条件；`--offline-tasks-only` 为绕开它而存在；
  3. #550/#556/#561 等新票把注意力拉到“成片质感/AI 味/翻页感”，与“换发动机、换驾驶舱”的旧 PRD 路线分叉；
  4. `ONLINE_ASR_BLOCKED` 被加入 `runtime_readiness` 后，正式入口在生产层对账号项目变成 0% 可用（§2），使“工作台驱动生产”在物理上无从谈起；
  5. ADR 编号碰撞（PRD 拟 ADR-023 vs 实际 ADR-023 compositor）让 PRD 的 §17 延后项无主。

### 6.2 `docs/MOTION-WORKFLOW-SPEC.md`（前 120 行）

- §1 Boundary（`:15-24`）：**唯一生产全片合成器是 active frozen Easel pin**（当前 v0.3.0 / `bb3c8ff0`；v0.2.1 仅回滚）；“MotionClone and other approved local engines can supply authorized shot assets; they do not replace the compositor, merge runtimes or grant source rights”。→ 与 §5.6 的 clip 后端一致，**没有 HyperFrames 全片合成器的位置**。
- §2 Delivered contracts（`:26-35`）：motion sample gate、motion handoff、real-source duration、driver QC binding、router→brief→M5、S4 stage policies。
- §2 编辑建议（advisory，`:37-84`）：`make_content.py check --visual-advice` 只出建议；不选片、不读像素、不改门禁。
- §3 Commands（`:95-108`）：直接列 `m5_production.py`、`qc_video.py`、`qc_visual.py` 为合法命令 → 与“诊断路径”的提示并存，是 Agent 被逼进旁路的另一来源。
- §4 Always/Ask/Never（`:115-129`）：Always 一条是“one manifest and one active asset per placement”、receipts 逻辑路径、注册 table；Ask Owner 一条是“任何 MotionClone/Easel/media-use pin 变更”。

### 6.3 `docs/PRD.md` 相关章节

- §14 Easel Integration（`docs/PRD.md:208-224`）：pin v0.3.0 `/ bb3c8ff`（1071 baseline + 14 overlay）；Extension priority `ADAPTER > EXTENSION > CUSTOM SKILL > PATCH > FORK`；No upstream source modification；Upgrade 需 Founder 批准 + 回归；“**Executed surface today: six files** — `assemble.py`、四个 card/article 脚本、`tts.py`”；agent/gateway/workbench/browser publishing “available upstream and are **not** integrated here”，采纳需 ADR-002 被取代（ADR-015 D1）。
- §16 Human Gates（`:230-235`）：Automated QC PASS ≠ Production Ready；Founder Review；见 ADR-005。
- §19（`:250-254`）：Provider 失败 → LocalFallbackProvider；fallback 记 receipt；永远不 `production_ready: true`。
- 与 PRD-EASEL 的边界：PRD-EASEL §1.4 明确“本文只提议新 ADR，不代签；不改写 PRD.md §14 的 Executed surface”。

---

## 7. Issue / PR 归并地图（任务 5）

> 归属类别：**纠正线路**（让正式入口能跑、消除死锁/矛盾）、**引擎统一**（整集合成器/动效后端/引擎路由）、**工作台三驱动**（driver/host/CLI 三驱动面）、**交付与平台**（平台原生、发布、封面、BGM 曲库、素材供给）、**已过时或重复**。
> 快照中 `gh` 返回 `ERROR` 的票：状态/正文/评论**数据缺失**，下表标 ⚠️；建议主控复抓后再最终归类。

| 编号 | 标题 | state/labels（快照） | 核心诉求 | 最新进展/为何卡住（引用评论） | 归属 | 处置建议 |
|---|---|---|---|---|---|---|
| #251 | [EPIC] ContentOps VNext - full media content production & ops workbench (M1-M6) | OPEN；`type:epic`,`ready-for-human` | 总 epic：M1 X 日常→M2 图文 Studio→M3 视频线（Easel 能力矩阵+对比+stage I/O/fingerprint/resume）→M4 跨媒介复用→M5 本地工作台+交付中心→M6 试运营 | 评论：2026-12-29 OSS 能力审查 5 项目，Phase 1 7 个 PR 已并（#520/521/522/523/524/525 状态各自）；“NO premature 'Easel deprecated'. M3 must run a real native-vs-wrapper comparison”；Phase 1-03 是 #173（workbench & handoff review，`ready-for-human`，live workbench `NOT_RUN`） | **工作台三驱动 + 纠正线路**（epic 层） | 保留为总 epic；在 body 增加“视频线死锁 #X”与“三驱动工作台决策”子项；不复制第二个 harness（epic 明文） |
| #173 | （标题从摘要不可见） | OPEN；`['ready-for-human']`（摘要行）；正文 ⚠️ **ERROR 数据缺失** | 从 #251 评论可知：#173 = “Easel v0.3.0 workbench & ContentOps handoff review（pinned；`gzh-design` AGPL excluded）”，PR #532 `69430d23` 离线 handoff/GHZ exclusion audit 7/7；live workbench `NOT_RUN` | 评论：Phase 1-03，`ready-for-human` | **工作台三驱动** | 保留；建议补抓正文后，将“离线 handoff 审计”与“真实 host 启动”拆开验收；与 #464 的 compositor 决策解耦 |
| #199 | [M5][FOLLOW-UP] Complete dual-account native video acceptance and human review | OPEN；`track:video`,`ready-for-human` | 真实交付验收：Motion Canvas 真导出、Bilibili 16:9 原生、1024 ≥70% 真实录屏、双账号 Easel 成片、Founder 视觉审、可复现性 | 最新评论：两账号机器对标 0 PASS/…；待整改见 #556、素材缺口 #554、来源策略 #555；“本轮在共同本地代码树 c07bf1bb 使用三段自制合成视频…未做真人账号” | **交付与平台** | 保留；它是**验收**票不是机制票；把“真实录屏/人审”留在此，机制缺口全指 #554/#555/#556 |
| #253 | [VNext][P0] Unified production & delivery gate enforcement | OPEN；`area:m5`,`ready-for-human` | 无合法/诊断路径可绕门禁；Bundle 非 approved 不可消费；handoff blockers→M5Blocked；交付先过 `delivery_gate`；agent driver STRICT+preflight；dispatch 非零；微信 material/draft 权利门 | 评论：AC1/2/3/5/6 已离线证据；“AC4（agent-drive produce-video 未经签字文案不得渲最终成片）`tests/test_agent_driver.py` 覆盖”；178 passed 0 skipped；剩余真实账号/外部调用 `NOT_RUN` 仍 OPEN | **纠正线路** | 保留并**举为唯一门禁权威**；把本报告 §2 的“门禁自相矛盾”作为新 AC（AC7：账号项目正式入口可达且必过 ASR 授权或本地替代）挂到 #253，不要新开票 |
| #290 | （标题 ⚠️ **ERROR 数据缺失**；“[M3][…]” 系列） | OPEN ⚠️ | 从 #291/#294 的“上级跟踪：#290；全局：#251”推断：视频线 M3 的父票 | 数据缺失（推测其子票 #291/#294 等） | **纠正线路/引擎统一（父票）** | 复抓后决定：若 #290 = “M3 视频线 experiment”，建议将“正式入口死锁”与“翻页感”挂为 #290 子项（但 #290 自身可能已被 #550 取代→ 待裁决） |
| #291 | [M3][290-A] 中文 AI 配音纠音：多音字与数字须可定点复听 | OPEN；`track:video`,`ready-for-human` | 读音覆盖：句级 cue 读法覆盖、字幕不变；配音前判音→后验音→精准回改；不全局替换多音字；人耳批准 | 评论：Draft #485/#491 已合；源状态同步为 closed 分支；机器对标确认旁白是 AI 味最大来源（SAPI LRA 2.6/2.2 LU，句间静默 0.62–0.84 s）→ D04 / D-5；配音路线拍板 MB-08 | **交付与平台（声音）/ 纠正线路** | 保留；把“配音路线拍板（MB-08）”与 #550 的下一步“真实工程案例 + 作者声轨”合并，避免两处拍板 |
| #292 | （标题 ⚠️ **ERROR 数据缺失**） | OPEN ⚠️ | 从 #311/#550/#556 提及：“#292（动效机制）”“#292 → 短视频/动效” | 数据缺失 | **引擎统一**（待复抓） | 复抓后若为“动效机制/多引擎”，与 #464 的“compositor policy”合流；本报告 §4.3 的“static/无转场”作为证据附上 |
| #293 | （⚠️ **ERROR**；TLS handshake timeout） | 数据缺失 | — | — | 待定 | 主控复抓 |
| #294 | [M3][290-D] 成片质量闸门：镜头、同步、双语、听感、素材权利 | OPEN；`track:video`,`ready-for-human` | 成片质量闸：SHA/指纹绑定；技术解码/关键数据/文案/音画语义/观看审美各独立状态；中英同物理行；360/390 本地检查；BGM/SFX 合规；人工听审 | 评论：Draft #487/#491 已合；D01 静帧、D07 时长低于 30s 下限、D09 无 BGM/SFX；“已失败的真实次序留记录” | **交付与平台（质量门）** | 保留；把本报告 §4.3 的“硬编码 static / 无转场 / 一句一镜”作为质量门根因证据；与 #561 的二轴记分卡对接 |
| #295 | （⚠️ **ERROR 数据缺失**） | OPEN ⚠️ | #556 提及“#295（跨题材复跑）”“1024 真实外部录屏 0% → 落点 #295/#199” | 数据缺失 | **交付与平台**（推测） | 复抓后决定与 #199 合并或保留为题材覆盖票 |
| #311 | [M3][P1] 视频递交的指定重渲请求必须在目标镜头实际绕过缓存 | OPEN；`track:video`,`ready-for-human` | `rerender_shots` 必须只对指定 placement 绕过缓存，其它沿用；不支持的后端阻断而非伪报；正反例；真实引擎复验 | 评论：PR #345 已合 `70bb1dbf`；PR #513 补 10 个未接 test（112/112）；“经授权的真实固定 Remotion/Huashu/Easel 环境中…复验” 仍 `NOT_RUN` | **引擎统一/纠正线路** | 保留；它揭示的真实问题是“局部改 → 全片重来”的另一半：缓存粒度只在 clip；把 §4.4 的“整片重合成”作为新要求（若要做局部镜头工作台，必须改 compose 粒度） |
| #319 | [M3][P0] 视频合成失败应保留上一受审成片，候选通过完整检查后再替换 | OPEN；`track:video`,`ready-for-human` | 合成先写候选→完整解码+版本校验→原子提升；失败/中断保留旧 final；旧 QC 不继承 | 评论：PR #431 `01d89150`、PR #442 `d631ab4e` 已合（事务锁、崩溃恢复、旧 QC 不继承、compose attempt identity）；`tests/test_m5_compose_recovery.py` 5/5；只差真实生产 | **纠正线路（恢复）** | 保留；本报告 §4.4 的 `m5_transaction` 即其实现；它的“事务恢复”已覆盖，但不是“工作台编辑后局部重跑” |
| #320 | [M3][P0] 在线语音回检应独立获得音频外发与费用授权 | OPEN；`track:video`,`ready-for-human` | 本地配音只走离线检测或标人工复核；在线回检需 `audio_sha256/processor/purpose/expires_at/cost_scope` 授权，缺许可不传输；未知结果先对账 | 评论：PR #430 `81c7f2d2`、#441 `84d788a5` 已合；`tests/test_m5_asr_boundary.py` 27/27 + `test_m5_asr_gate` 35 passed；“授权绑定…缺失/过期/不匹配/超额在读取凭据与外发前失败关闭” | **纠正线路（**根因与 §2 的 `ONLINE_ASR_BLOCKED` 直接相关**）** | **最高优先**：本报告 §2 的 `ONLINE_ASR_BLOCKED` 就是这条“在线 ASR 需单独授权”被实现为“**一律阻断**”。把“允许本地 ASR/人工听审作为正式通道”的解法在此票拍板（回流 ADR-021 + #253） |
| #437 | [VIDEO] Operator BGM library used by the video production workflow | OPEN；`track:video`,`ready-for-human` | 5 首 BGM 曲目目录、本地授权记录、按项目确定性选曲、18 dB 裕量接入 preflight + M5 storyboard | 评论：PR #438 `0bbe073d` 已合（`config/media/bgm-library.json` 5 首元数据、`tests/test_bgm_library.py` 34/34）；“5 首实际授权音频文件本地就位、固定引擎最终混音实跑与具名人耳听审验收仍为 NOT_RUN”；#556 D09 证实“本机音频目录不存在” | **交付与平台** | 保留；把“本机音频文件缺失”作为阻塞 enrichment 项挂到 #550 的下一步素材清单 |
| #464 | [ADR][#238-R3] Decide episode compositor policy: Easel-only vs HyperFrames compositor | OPEN；`type:governance`,`track:video`,`ready-for-human` | 写 ADR 明确：保留 Easel v0.3.0 作为唯一全片合成器，还是授权 HyperFrames；**Gate：未批准前无任何 `engine_registry.json`/`engine_router.py`/`scene_engine.py`/`compositor.py`/`render_hyperframes.py`** | 评论：PR #474 只合了 Draft 评估 ADR-023；生产冻结在 Easel v0.3.0；全片 HyperFrames 对比 `NOT_RUN`；“引擎路线拍板项已在 #556 登记为 MB-06（维持冻结 Easel 拼接 / Remotion 整片 / HyperFrames）” | **引擎统一（决策中心）** | **保留为唯一裁决点**；本报告 §4.3-4.4 的根因（static/一句一镜/无转场/无 compositor 路由）应作为 #464 的输入证据；三驱动工作台中的“引擎切换”不得先于本 ADR |
| #550 | 视频线效果升级：消除 AI 味与翻页感（OpenMotion/VibeMotion 调研、根因排查与连续化规划） | OPEN；labels 空 | 目标：接近头部技术/AI 博主观感；当前“AI 味+翻页感”未解（`NOT_SOLVED / 实际成片渲染验收 NOT_RUN`）；外部 OpenMotion/VibeMotion 结论：不建议第 6 个渲染器；借鉴 Motion.md 逐秒拆解 + “不清屏重置、跨镜头保留锚点对象、语义状态推进”；根因：`motion.allowed` 只有 PPT 类、palette 打架、单张静帧 5.8–8.9 s、prompt 审美锁定；已交付 v4.2（30.400 s，SHA `d30ff809…`）；Draft PR #559；下一步“真实工程案例 + 作者声轨 → 盲审 + T6” | 评论：v4.2 0 PASS/9 PARTIAL/3 FAIL/2 NOT_RUN；“5 个独立的单镜短片作坊 + 1 个拼接台”；“Remotion 渲染 4–8 秒独立静音小片段…Easel 硬切拼贴 = PPT 翻页 + 多工具画风缝合感” | **纠正线路（核心）+ 引擎统一** | **核心票，保持开放**；把本报告 §4.3/4.4 的硬编码/默认值/单次全量合成作为“根因代码证据”；为“三驱动工作台”给出两个必做纵向切片：①visual_shots 多 placement+weights 的 authoring 路径；②storyboard 增 transition/ken-burns 或改用多镜 clip 的连续性 |
| #552 | （⚠️ **ERROR 数据缺失**） | OPEN ⚠️ | #550/#557 提及“#552（Motion.md 蓝图的制作与返工成本）” | 数据缺失 | **纠正线路/工作台**（推测） | 复抓；若确为“Motion.md 蓝图/返工成本”，与 #550 的“根因”合并为同一条研究线 |
| #554 | [P0][VIDEO] 素材获取与证据链：M5 缺少 acquisition 阶段（外部图片/新闻/录屏/生成图） | OPEN；`area:m5`,`track:video`,`priority:p0`,`ready-for-agent` | 补 acquisition：需求单 → 终端实拍 → 真人录屏 → stock → 音乐/SFX → 接进 `stage_assets/stage_storyboard`；1024 ≥70% 真实屏幕证据；stock `evidence_capable=false` | 评论：Round-2 审计列出 6 个接线断点；PR #559 分支已落地 `prepare_recording_derivative.py`、`stock_fetch.py`、`build_terminal_capture_plan.py`、`admit_capture.py`、`material_plan_required`、`stage_material_plan`、`qc_video` rhythm checks；仍未闭环：真实录屏/终端证据、media-use runtime lock v2、BGM/SFX 音频来源、M5 整片端到端 | **交付与平台** | 保留；`ready-for-agent` 的 S1–S6 已是明确切片；与 #550 的“下一步真实工程案例”合并执行环境 |
| #555 | [P0][VIDEO] 素材来源策略选型：抓取 / API 生成 / 自有录屏 的边界与决策 | OPEN；`track:video`,`priority:p0`,`ready-for-human` | D-1..D-6 拍板：三条线边界、新闻素材、生图是否进 `explanation`、stock 凭证预算、BGM/SFX、参考复刻使用边界 | 评论：外部调研结论（Pexels 停发新 key、Pixabay 缓存 24h 默认 1280、Openverse、Wikimedia；direct_observation 只能用自有录屏+终端证据；decoration/空镜 stock；generated 仅支持层） | **交付与平台（决策）** | 保留为**Owner 决策票**；把 D-5（BGM/SFX）与本报告 §4.3（无 BGM/SFX 物理事实）一起呈给 Owner |
| #556 | [P1][VIDEO] #550 机器对标质量缺口整改清单（D01–D10 + MB 复核） | OPEN；`track:video`,`priority:p1`,`ready-for-agent` | D01..D10 逐条整改 + MB-01..12 复核 + MB-06/07/08 待拍板；验收“每条有实测证据或标 NOT_RUN” | 评论：主链根因评估（SAPI 默认 `m5_pipeline.py:71-85`；`SILENCE_SECONDS=0.28` `m5_production.py:61`；默认 `image_motion=static`；`qc_video` 不测活跃帧率/静止/静音离散；media_use/bgm_library 默认 DISABLED；`make_content answer` 的 `NARRATION_CHOICES` 只有 `minimax-clone|sapi`）；v4.2 复测 | **纠正线路（清单）+ 引擎统一** | 保留为整改清单；把 D01/D06/D07/D09 与 §4.3、§4.4 的硬编码值一一对应；MB-06 → #464，MB-08 → #291/#320 |
| #557 | [P1][VIDEO] 参考复刻闭环（reference-replication-loop）接入视频线主链 | OPEN；`track:video`,`priority:p1`,`ready-for-agent` | 合 `41d76e90` 分支的 `reference_ingest/replication/replication_loop`；接入 `sources/assets.json`→`stage_storyboard`→`stage_motion`；参考≠证据 | 评论：分支未合 main、未接主链；三段参考观察草稿；“probe 缺具名权利批准，未进入 M5”；分支相对 `origin/main` ahead 1 / behind 3 | **引擎统一/纠正线路** | 保留；`ready-for-agent` 的合并与接线；与 #464 的关系：参考复刻只产“镜头语法”（不产合成器），不阻塞 |
| #561 | [P1][VIDEO] 成片评估标准：工程轴 E01–E12 + 创作轴 Q01–Q14 两轴记分卡 | OPEN；`track:video`,`priority:p1`,`ready-for-human` | 可测量、可复算、带当前字节绑定的判定；E10/E11/E12 阈值；一次运行输出两轴 JSON+MD | 评论：E10 已写 `config/media/video-eval-rubric.json`（`founder_adopted`）并接入 `qc_video.py`（`rhythm_static_hold`/`rhythm_pause_uniformity`/`rhythm_total_silence`；`rhythm_active_frame_ratio` 暂 WARN 因 `tests/test_m5_evidence.py` 3s testsrc2 夹具误伤）；E12 已落地；E11 未实现 | **交付与平台（度量）** | 保留；把本报告 §4.3 的 `image_motion/static/pad_mode` 作为 E10 的“主链缺口”证据，E11 归到工作台/质量可见化 |
| PR #423 | fix(video): 同一受审成片和本期文案进入各平台本地制作交接 | OPEN draft；`mergeable=CONFLICTING`；head `feat/video-reviewed-platform-chain` | 本地工程移交：五平台/八账号目标、本地分槽、人工交接合同；不合并、不投递；静音诊断不是完整节目 | 最新评论：4 个 standalone 离线模块切片已分别并入 main（#511/#512/#514/#516 的 `423-B1..B4`）；“keep this draft as the source for separately scoped recording intake, local ASR and native-production gaps”；`mergeable=CONFLICTING`；CI 曾全红（run 51754220485：Repo policy/Windows/Ubuntu failure，jobs API 0 steps） | **交付与平台** | 不合并；把它**按切片拆票**（recording intake/本地 ASR/native 16:9 各自挂 #199/#554），关闭 Draft 或转 `superseded` 并在 #253/#199 留指向；不要复用一个 conflicting 的 draft 当权威 |

**归并后的四类“保留/合并”建议（汇总）**：
- **纠正线路（入口死锁 + 门禁 + 恢复）**：#253、#320、#319、#311、#550（根因）、#556。
- **引擎统一（合成器/子片/路由）**：#464（唯一裁决点）、#292（待复抓）、#557。
- **工作台三驱动**：#251（epic）、#173、#290（父，待复抓）、#552（待复抓）、本报告新增“driver→make_content run”变更。
- **交付与平台**：#199、#294、#295（待复抓）、#437、#554、#555、#561、#423、#291。
- **已过时/重复**：#293（数据缺失，无正文，可能是一次失败的抓取快照，不要单独行动）；PR #423 的 draft 应转 superseded；#251 评论中“Phase 1 各票”已 CLOSED 的不再行动。

---

## 8. 测试接缝与变更回流清单（任务 6）

### 8.1 `config/ci/test-suites.json` 中与本审计相关的真实测试（20 个，均存在）

| 测试文件 | 覆盖什么（与本文相关） | `test-suites.json` 行 |
|---|---|---|
| `tests/test_production_gates.py` | 8 门禁；`test_complete_project_still_blocks_automated_video_without_authorized_asr`（`:211-220`）；**改 §2 死锁必须改它** | `:365` |
| `tests/test_m5_evidence.py` | M5 evidence 链（`stage_script`/claims/assets） | `:333` |
| `tests/test_m5_compose_recovery.py` | 事务恢复、旧 QC 不继承、失败保全 | `:337` |
| `tests/test_m5_motion_integration.py` | motion 调度 + 缓存 + rerender（#311） | `:253` |
| `tests/test_m5_authored_motion_boundary.py` | authored motion 边界 | `:261` |
| `tests/test_m5_pronunciation.py` | 读音/纠音（#291） | `:265` |
| `tests/test_m5_asr_gate.py` | 账号绑定的 ASR 回检门（`SKIPPED` 仍阻断） | `:48` |
| `tests/test_m5_asr_boundary.py` | 在线 ASR 授权边界（#320） | `:52` |
| `tests/test_m5_media_use_workflow.py` | media_use 阶段 | `:393` |
| `tests/test_m5_media_traceability.py` | 媒体溯源 | `:397` |
| `tests/test_m5_bundle_handoff.py` | Bundle/handoff 门禁（#253 AC1/2） | `:597` |
| `tests/test_brief_to_m5.py` | `m5_bridge` 写 script.json/claims/source-refs | `:465` |
| `tests/test_agent_driver.py` | driver plan/run/STRICT（迁移到 `make_content run` 需改） | `:601` |
| `tests/test_easel_host_guard.py` | host guard 路由拒绝、依赖缺口 | `:549` |
| `tests/test_easel_offline_task.py` | scaffold/evidence 离线任务 | `:581` |
| `tests/test_easel_workbench_overlay.py` | workbench overlay 校验 | `:569` |
| `tests/test_motion_build_reliability.py` | motion 构建可靠性 | `:181` |
| `tests/test_motion_handoff.py` | MotionClone/HyperFrames handoff 校验 | `:377` |
| `tests/test_motion_sample.py` | 4–8 s 静音子片门 | `:373` |
| `tests/test_easel_runtime_safety.py` | runtime 安全/pin/引擎切换 | `:565` |

另：`tests/test_animation_backend.py`、`tests/test_animation_cache_integrity.py`、`tests/test_hyperframes_import.py`、`tests/test_qc_verdict.py` 等文件存在于 `tests/`（`Glob` 命中），但其 `test-suites.json` 注册行本次未逐条核对（manifests 在 `:549-601` 区间之外），按 `AGENTS.md` “未登记=不跑”，接入前需确认。

### 8.2 要纠正线路 + 建三驱动工作台必须做的 ADR 变更回流项

> 规则：`AGENTS.md:289`（“Change backflow…When implementation reveals that the spec, an ADR, the data model or the issue is wrong, STOP coding…Surface ADR conflicts explicitly instead of silently overriding them”）+ 规则 5/6（`AGENTS.md:21-26`：冻结 Easel v0.3.0 / 不跟上游）+ 8 门禁顺序（`production_gates.py:56-65`）。

| # | 冲突 | 涉及 ADR/规则/代码 | 选项（2–3） | 推荐 |
|---|---|---|---|---|
| 1 | **正式入口恒失败**：`ONLINE_ASR_BLOCKED` 无条件阻断与“治理行是唯一生产入口（ADR-021）”直接冲突；`tests/test_production_gates.py:211-220` 锁定失败；#320 的授权边界被实现成“一律拒绝” | ADR-021（`docs/adr/ADR-021-stable-production-gates.md:37-44, 61-62, 94-97`）；`production_gates.py:643-649`；#320（#441 评论） | **A** 把阻断改为条件阻断：允许本地离线 ASR 通过 / 或具名“人工听审授权”凭证（新增 `receipts/asr-egress-authorization.json` 复用 #320 的字段）→ 需要 `test_production_gates.py:211-220` 改为“无授权→阻断，有授权→放行”；**B** 保留阻断，但新增一个与 `make_content run` 同地位的“本地离线生产”入口，并修订 ADR-021 的“one stable CLI”；**C** 撤回账户门禁对 `account_slug` 的强制（与 `answer` 写 `account_slug`（`production_gates.py:201-208`）相抵，会破坏 DNA 驱动） | **A**（最不破坏 ADR-021 与 #320；需要在 #320/#253 上写下授权字段的具体 schema 与“本地 ASR 结果=证据还是诊断”的裁决） |
| 2 | **driver 的 produce-video 步骤必败**：`driver.py:149-150` 调 `produce_video.py --mode STRICT`，而 `produce_video.main()` 的非 diagnostic 路径要求 intent+readiness → 与 #253 AC4“agent-drive produce-video 必须 STRICT+preflight”字面满足但永远 BLOCKED | ADR-017 D2（`docs/adr/ADR-017-coding-agent-driver.md:29-41`：fixed argv）；`driver.py:141-155`；`produce_video.py:1113-1136`；#253 AC4 | **A** 把 driver 的 `produce-video` argv 改为 `python scripts/make_content.py run --project … --mode STRICT`（回到 ADR-021 的 stable CLI），并新增 `produce-video-preview`（READ/PRODUCE，`--diagnostic --mode REVIEW`）供本地预览；**B** 保留 `produce_video.py` argv，同时按第 1 项修 `runtime_readiness`；**C** 新增 ADR 明确“driver 生产步骤只允许走 diagnostic”，等于放弃 #253 AC4 | **A + 第 1 项**；同步修订 `tests/test_agent_driver.py` 的 argv 断言与 #253 ACC4 描述 |
| 3 | **8 门禁顺序与 ADR-021 的 7 门禁不一致**：ADR-021 文档（`:37-44`）写 7 个 VIDEO 门禁（无 `precopy_research`）；代码 `GATES` 是 8 个（`production_gates.py:56-65`），`check()` 追加顺序为 1..8；PRD #556 评论说“文档口径收敛为 8 gates” | ADR-021；`production_gates.py:56-65, 1076-1146`；#556 评论“8 gates” | **A** 修订 ADR-021（或新增 ADR-0xx）把 `GATES` 8 项 + 顺序写成规范，并注明 #661 的 `ONLINE_ASR_BLOCKED` 在第 7 位；**B** 保持 ADR-021 7 项，另文 `precopy_research` 为“第 8 项扩展”，在 `GATES` 注释里回指；**C** 不改文档，靠代码注释（违反规则 10 的 freshness） | **A**：单一 ADR 列出 `GATES` 元组原文及顺序（放 `production_gates.py:56-65` 的引用），并加一致性测试断言 `len(GATES)==8` 与文档一致 |
| 4 | **“翻页感/无转场”与 MOTION-WORKFLOW-SPEC §1 的“唯一合成器 = 冻结 Easel”张力**：修画面连续性的直觉是换/加合成器，但 §1 禁止；代码里 `image_motion=static`/`pad_mode=trim`/无 transition 是根因 | `docs/MOTION-WORKFLOW-SPEC.md:15-24`；`m5_storyboard_stage.py:328-344`；`storyboard_adapter.py:251-257`；ADR-023 D1（`:55` 禁 engine/router/compositor）；规则 5/6 | **A** 不换合成器：在 M5 侧扩展 `script.visual_shots`（多 placement/weights 已支持 `storyboard_adapter.py:164-196`）并给 storyboard 增 `transition`/`ken_burns` 字段，由 `assemble_easel` 在上游调用外实现（不改上游）；**B** 等 #464/ADR-023 B1–B11 后授权 HyperFrames/Remotion 整片合成器；**C** 只改“每句多镜 + 子片动效”（`m5_motion_stage` 现有 clip 后端），不动 storyboard contract | **A 先做**（与冻结 pin 兼容，且直接击中 §4.3 的硬编码）；**B 不可先行**，必须走 #464；C 作为 A 的补充（同一句多 placement 时用 weights） |
| 5 | **工作台三驱动与 ADR-016 D2（host 只读）/ ADR-022 D3（唯一离线任务 API）**：若“三驱动”包含在工作台里点按钮触发生产，就与 host 只读和“1 写 3 读”冲突 | ADR-016 D2（`ADR-016:48-66`）；ADR-022 D3（`ADR-022:61-…`）；`host.py:349`（`OFFLINE_DRAFTS_ONLY`）；`offline_task.py:1-7, 536-748` | **A** 三驱动 = CLI（`make_content`/`m5_production`）+ coding-agent driver（`driver.py`）+ host 只读面板（仅看状态/回执）；生产只由前两者执行，host 永不触发 stage；**B** 扩展 host 的离线任务 API 到“触发 M5 stage”（需新 ADR 修订 ADR-016 D2 与 ADR-022 D3，并补 guard 审查）；**C** 新建独立本地应用（非上游宿主）作为第三驱动，不碰 `host.py` | **A 为基线，B 需单独 ADR**；若 Owner 要“在网页里按一下出片”，走 B 的新 ADR，不要偷偷扩 API |
| 6 | **ADR-007 的 stage 序与 `build_locked` 实际序不一致**（ADR-007: `sources→assets→claims→script→…`，代码是 `preflight→bundle→sources→media_use→bgm_library→claims→assets→script→narration→…→motion→subtitles→storyboard→avatar→compose/QC/visual_qc/review`） | ADR-007 `:33-34`；`m5_pipeline.py:619-847` | **A** 更新 ADR-007 的序列（或在 ADR-007 增“实际锁定序列”表）并注明 `ensure_source_refs` 在 `build_locked` 内被调用（`m5_pipeline.py:678-680`）；**B** 新增 ADR “M5 stage graph v2” 取代旧序列；**C** 只改代码注释 | **A**；同时把 `docs/MOTION-WORKFLOW-SPEC.md:26-35` 的 contract 表指向新序列 |
| 7 | **引擎路由“零实现”与 PRD §17 的“换发动机/换驾驶舱”目标**：PRD-EASEL 提议“先换发动机、再换驾驶舱”，却从未落地 `engine_registry/engine_router`；而 ADR-023 D1 明文禁止在 #464 裁决前新增这些文件 | PRD-EASEL `:40-43, 534-540`；ADR-023 `:55`；`Glob` 0 命中 | **A** 承认现状：引擎路由不在本阶段，先做 #464；PRD-EASEL 的 ADR-023 拟名冲突已在 ADR-023 头部记录（`:8-10`），用新 ADR 编号（如 ADR-024/026）重新起步；**B** 在 #464 裁决后一次性建 `engine_registry` + `engine_router`；**C** 只在 `motion_backend.py` 上扩“子片后端路由”（已有），不建整集合成器路由 | **C 立即 + B 待 #464**：`motion_backend` 已经是 clip 级路由，不要把它说成引擎路由；整集路由必须等 #464 |
| 8 | **HyperFrames 版本/入口分裂**：`hyperframes_import.py` `0.8.222` vs `motion_handoff.py` `0.8.33` vs authoring 文档 `0.10.46`；ADR-023 说“不选、不装、不 pin” | `hyperframes_import.py:1-7, 34`；`motion_handoff.py:35-39`；`ADR-023:37` | **A** 在 `docs/EASEL-CAPABILITY-INVENTORY.md` / ADR-023 记录“三个数字分别属于哪条路径”，并提供一个 `runtime/hyperframes-*.lock.json`（若日后引入）；**B** 先统一为单一“待评估版本”，在 #464 前不新增 lock；**C** 不动 | **A 的记录/文档化**；实际版本冻结只在 #464 批准后 |
| 9 | **规则 8（AUTO/REVIEW 免执行授权）+ 规则 5/6（冻结 Easel）+ 规则 10（文档 freshness）+ #253 AC4（STRICT）**：`produce_video.main()` 强制非 diagnostic 必须 STRICT（`produce_video.py:1101-1108`），但 `make_content run` 的 `--mode` 可选 AUTO/REVIEW（`make_content.py:436`）且 `produce()` 对 AUTO 跳过 copy review（`produce_video.py:909-914`）；若按第 2 项迁移 driver 需明确哪条路走 AUTO | AGENTS 规则 8（`:28`）；`produce_video.py:909-914, 1101-1108`；`make_content.py:434-439`；#253 AC4 | **A** 把 `make_content run` 的 `--mode AUTO/REVIEW` 也要求 `--diagnostic`（对齐 `produce_video.main()`），并如第 2 项拆出“preview”步；**B** 保留 `make_content run --mode REVIEW` 作为“本地草稿预览”，在 ADR-021 补一条“REVIEW 仅本地预览、禁用 com pose 到交付”；**C** 维持现状，靠人记住 | **A + B 的文档化**：让所有“免 copy review”的入口都显式 `--diagnostic` 或 `--preview-only` 命名，并在 ADR-021 写清 |

### 8.3 建议的最小变更回流顺序（不写代码即可先做）

1. 在 **#320** 拍板“本地离线 ASR/人工听审如何成为 `ONLINE_ASR_BLOCKED` 的合法解”，同步改 `tests/test_production_gates.py:211-220` 的断言（第 1 项）。
2. 在 **#253** 新增 AC“账号项目 `make_content run --mode STRICT` 可到达 produce（过 8 门禁）”；把 driver 迁移到 `make_content run`（第 2 项）。
3. 在 **ADR-021**（或新 ADR）写 8 门禁顺序 + `GATES` 元组（第 3 项）；同步 `docs/DEVELOPMENT-STANDARD` / `docs/CURRENT-STATE` 的“8 gates”口径。
4. 在 **#550 / #556** 把 §4.3 的硬编码（`image_motion=static`、`pad_mode=trim`、`shot.motion=static`、无 transition、一句一 placement）列为 D 项根因证据，先做“authoring 多 placement + transition/ken-burns”切片（第 4 项 A）。
5. 在 **#464/ADR-023** 明确：本阶段不做整集 compositor 路由；`motion_backend` 是 clip 路由（第 7 项 C），全片切换只走 B1–B11。
6. 在 **#173 / #251** 把“三驱动”写成明确边界：CLI + coding-agent driver 执行，host 只读（第 5 项 A）；若 Owner 要网页内触发生产，另开 ADR 修订 ADR-016 D2。
7. 在 **ADR-007** 对齐 `build_locked` 的 stage 序列（第 6 项）；在 `docs/MOTION-WORKFLOW-SPEC.md` 的 contract 表同步引用。
8. 为“三驱动”补一个明确“当前不是工作台”的现状说明（`offline_task.py` 只能写 drafts；`host` 依赖 `sse_starlette` 等 4 个模块；#173 的 live workbench 为 `NOT_RUN`）。

---

## 9. 审计结论（可直接作为下一步讨论底板）

- **一句话**：仓库的视频线有“三个层级彼此不连通”——① 治理门禁层（`production_gates`）把账号项目锁在 `ONLINE_ASR_BLOCKED`；② 生产层（M5）本身可跑但只能从诊断旁路进入，且默认镜头模型是“一句一静帧硬切”；③ 工作台/驱动层（driver/host/offline_task）只做到“只读观察 + 离线 scaffold”，驱动步骤又指向被锁死的入口。因此 Agent 只能去 `--diagnostic` / `m5_production.py`，而这两条都不该是生产。
- **可立即落地的“不动上游”的两条纵向切片**：
  1. **入口联动**：`driver.py:141-155` 迁到 `make_content.py run` + `production_gates.py:643-649` 的授权化（需 #320 决策 + 测试改）；
  2. **镜头模型**：在 `script.visual_shots` 多 placement（`storyboard_adapter.py:164-196` 已有 weights）之上补 transition/ken-burns，并改 `m5_storyboard_stage.py:330-331` 的 `image_motion`/`pad_mode` 默认（不触上游，不改冻结 pin）。
- **必须先经过 #464/ADR-023 的事**：任何 `engine_registry`/`engine_router`/`compositor`/`scene_engine`/`render_hyperframes`，以及 HyperFrames 整片合成器。
- **数据缺口**：#173、#290、#292、#293、#295、#552 需主控复抓（快照 `ERROR` / TLS timeout），#251 的 sub-issues 列表为空；本文对其只做“从相邻票引用推断”，未当作事实。

---

*审计结束。本文所有行号均来自上述检出的仓库文件；未运行的任何命令/测试的结果不在此报告内。*
