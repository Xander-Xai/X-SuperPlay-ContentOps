---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 12 · 工作台核心：T4 ledger/schema 收敛 + T5 Project Host/CLI + T6 最小 Web 工作台 · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 12 · 工作台核心：T4 统一 ledger / T5 Workbench Project Host + CLI / T6 最小 Web 工作台（2026-12-31）

> 依据：[视频生产线路纠正 + 工作台蓝图规范](2026-12-31-video-pipeline-correction-spec.md)（§2 线路、§4 工作台蓝图、§5 票 T4–T9；本轮做 T4/T5/T6）、[Round 11 报告](2026-12-31-round11-pipeline-fix-report.md)（T1–T3 已落地）。分支 `feat/550-round2-material`（Draft PR #559）。
>
> 约束执行：仅 Claude Code；未调用 Codex；未合并 main；未自动批准 human review；未发布；未调用付费 provider；未改 `.runtime/easel/` 与 `Easel/`；未提交私有/绝对主机路径/版权素材；后台子进程均经 `scripts/process_utils.py`；未新增第三方依赖（Web 工作台为 stdlib `http.server`）。所有产出仍为本地证据：`production_ready` 仅由具名人工签名置位，`publish_authorized` 恒为 `false`。
>
> 范围：本轮实现 T4（统一 Project/Run ledger + receipt schema 收敛）、T5（Workbench Project Host + CLI）、T6（最小 Web 工作台）。T7–T9 未做，见 §6/§7。

## 0. 一句话结果

七个并行回执 schema 现在通过一个统一的**回执信封**（`contentops.receipt-envelope/v1`）汇入一个**项目账本**（`contentops.project-ledger/v1`，阶段/状态/时间/回执引用/哈希/决策/成本），并配一条**只追加、哈希链**的 checkpoint/决策日志与按内容哈希的**覆盖留档**（旧回执被覆盖也留底）。其上新增 **Workbench Project Host**（`contentops.workbench.host`）：CLI、Web 与 coding agent 调用同一组受校验命令，每个写命令返回 **operation receipt**（`contentops.operation-receipt/v1`，含命令、输入摘要、结果、时间、哈希链）；`approve`/`reject` 只接受具名 human actor，agent 路径被拒绝并留拒绝回执。新 CLI `scripts/workbench.py` 取代 `scripts/agent_drive.py`（旧入口标 deprecated、仍可用）。最小 Web 工作台（stdlib `http.server`，仅 `127.0.0.1` + token）列出项目、展示看板（阶段/门禁/等待审批/回执/下一步）并经同一 Host 命令执行 plan/validate/advance/approve/reject。

## 1. T4 统一 Project/Run ledger + receipt schema 收敛

### 1.1 改了什么

新增包 `src/contentops/ledger/`（既有回执写入方与既有测试**零改动**，兼容读取）：

| 文件 | 职责 |
|---|---|
| `src/contentops/ledger/receipts.py` | 回执注册表（schema 优先、文件名其次）+ 统一信封 `contentops.receipt-envelope/v1`；`classify` / `envelope` / `wrap_receipt` / `verify_envelope` |
| `src/contentops/ledger/events.py` | 只追加哈希链事件日志 `ledger/events.jsonl`（`seq` / `prev_sha256` / `event_sha256`，文件锁）；内容寻址归档 `ledger/archive/<sha256>/<name>`；`append_event` / `read_events` / `verify_chain` / `archive_bytes` |
| `src/contentops/ledger/project_ledger.py` | `build_ledger`（只读推导）/ `refresh_ledger`（快照 + 归档 + 追加 checkpoint）/ `verify_ledger`（链、头哈希、归档覆盖） |
| `src/contentops/ledger/__init__.py` | 包导出 |
| `scripts/project_ledger.py` | 账本 CLI：`show` / `events` / `refresh` / `verify`（`--project`、`--json`） |

**回执注册表**覆盖任务列出的 7 个并行 schema 与相关阶段回执：

| schema / 文件名 | kind | 账本阶段 | 状态/通过判据 |
|---|---|---|---|
| `contentops.engine-receipt/v1` | engine-receipt | render | `contract` → `RENDERED`/`COMPOSED`；`output.sha256` 为 64 hex |
| `contentops.video-receipt/v1` | video-receipt | render | `status`；通过 = `TECHNICALLY_CHECKED` |
| `contentops.m5-run/v1` | m5-run | production | `human_review`；通过 = 有 stages 且处于完成态且 `production_ready=false` |
| `contentops.produce-video/v1` | produce-video | production | `state`；通过 = `QC_PASSED`/`QC_WARN_HISTORICAL` |
| `contentops.make-content-run/v1` | make-content-run | production | `producer_state`；通过 = `QC_PASSED`/`AWAITING_MANUAL_REVIEW` |
| `contentops.qc-canonical/v1` | qc-canonical | qc | `overall`；通过 = PASS/WARN 且 `currency=CURRENT` |
| `contentops.visual-gate/v1` | visual-gate | visual_qc | `state`；通过 = PASS/WARN |
| `receipts/human-review.json`（无 schema） | human-review | review | `state`；通过 = APPROVED/CONTENT_REVIEWED 且 decision APPROVE/APPROVED 且有 reviewer |
| `receipts/compose.json`（无 schema） | compose | production | `status`；通过 = OK |
| `contentops.production-intent/v1` / `contentops.copy-review/v1` / `contentops.bundle-handoff/v1` | intent / copy-review / bundle-handoff | intent / copy_review / intent | 见 `receipts.py` |
| `contentops.graphic-package/v1` | graphic-package | production | `status=AWAITING_MANUAL_REVIEW` |
| `contentops.m5-preflight/v1`、`m5-sources/v1`、`claim-verification/v1`、`m5-script-check/v1`、`m5-assets-check/v1`、`m5-narration/v1`、`m5-subtitles/v1`、`m5-motion-stage/v1`、`receipts/visual-qc.json` | M5 阶段细项 | steps / visual_qc | 有判据的按判据，信息类回执 `ok=None` |
| `contentops.agent-driver-receipt/v1`、`contentops.operation-receipt/v1` | 运行回执 | operation | `status=OK` |

未注册 schema **不当作证据**：`kind="unregistered"`、`ok=None`（fail closed），并在 `validate` 的 `unregistered` 列表里显式列出。

**统一信封**（`contentops.receipt-envelope/v1`）字段：`kind`、`stage`、`owner`、`payload_schema`、`source`（项目相对路径）、`payload_sha256`（规范化 JSON 载荷摘要）、`file_sha256`（原始文件字节摘要，归档键）、`state`、`ok`（三态）、`recorded_at`、`modified_at`、`hashes`（嵌套 `*_sha256` 按点路径）、`cost`（`external_provider_calls` / `external_cost` / 原因）、`production_ready`、`human_review`。`verify_envelope` 可重算摘要并发现篡改。

**项目账本**（`contentops.project-ledger/v1`）：`project`/`slug`/`format`/`generated_at`、`stages`（固定顺序 `intent → copy_review → production → steps → render → qc → visual_qc → review`，缺回执记 `MISSING`，每阶段给出 `state`/`ok`/`updated_at`/`primary`/`receipts`/`schemas`）、`receipts`（信封列表）、`human_review`、`decisions`、`cost`（跨回执取 max，避免同一 run 重复计数）、`events`（条数/链头/是否完整）、`production_ready`（仅当人工审阅回执通过）、`publish_authorized: false`、`head_sha256`（覆盖账本内容，不含 `generated_at` 与 `events` 簿记字段，因此同一回执集重复推导得到同一头哈希）。

**append-only 与覆盖留档**：

- `ledger/events.jsonl` 只追加，逐行 `seq` + `prev_sha256` + `event_sha256`；`verify_chain` 能发现删行、改行、重排；损坏行 `read_events` 直接 `EVENTS_UNREADABLE`（fail closed）。事件类型：`checkpoint`、`operation`、`decision`、`receipt_superseded`、`receipt_removed`。
- `refresh_ledger` 先把**每个观察到的回执版本**按 `ledger/archive/<sha256>/<name>` 原字节归档（同哈希不重复写），再对相对上次 checkpoint 发生变化的回执追加 `receipt_superseded`（含旧/新 sha256），最后追加一条带完整快照映射的 `checkpoint` 并写 `ledger/ledger.json`；无变化时是 no-op（不追加事件、不重写 ledger.json）。上一版 `ledger.json` 也按内容哈希归档。

### 1.2 接口 / 命令

```powershell
python scripts\project_ledger.py show    --project projects\<slug> [--json]
python scripts\project_ledger.py events  --project projects\<slug> [--limit N] [--json]
python scripts\project_ledger.py refresh --project projects\<slug> [--actor <name>] [--json]
python scripts\project_ledger.py verify  --project projects\<slug> [--json]
```

Python API：`contentops.ledger.build_ledger(project, root=...)`（只读）、`refresh_ledger(...)`、`verify_ledger(...)`、`read_events(project)`、`append_event(...)`、`envelope(...)`、`classify(...)`、`verify_envelope(...)`、`wrap_receipt(...)`。退出码：`show/events/refresh` 0 或 4（坏项目/拒绝），`verify` 0 通过 / 1 有问题。

### 1.3 怎么用（边界）

- 账本是**推导视图 + 追加日志**：`show`/`status` 总是从磁盘回执实时推导，永远最新；`ledger.json` 与事件只在 `refresh`（或 Host 写命令自动 refresh）时落盘。
- 既有写入方（`make_content.py` / `produce_video.py` / `m5_production.py` / `qc_video.py` / `m5_review_stage.py` 等）**没有改动**，既有回执与既有测试完全兼容；账本通过信封读取它们。
- `verify` 会报「ledger.json 缺失/过期」「回执缺归档副本」「事件链被改」；`refresh` 修复前两者。

## 2. T5 Workbench Project Host + CLI

### 2.1 改了什么

| 文件 | 职责 |
|---|---|
| `src/contentops/workbench/host.py` | `ProjectHost`：读命令 + 写命令 + operation receipt + 门禁/权限 |
| `src/contentops/workbench/__init__.py` | 包导出 |
| `scripts/workbench.py` | Host CLI（list/status/plan/validate/ledger/review/run-stage/advance/approve/reject/serve） |
| `scripts/agent_drive.py` | 标 deprecated：docstring + 每次调用向 stderr 打印替代入口；行为不变（仍可用） |

**命令面**（CLI、Web、Agent 同一组函数）：

| 命令 | 类型 | 说明 |
|---|---|---|
| `list_projects()` | 读 | 扫描 `projects/*` 与 `projects/_local/*`（有 `project.yaml` 或 `graphic-input.json`），返回 slug/format/production/qc/human_review/waiting_on/next_step/has_final_video |
| `project_status(project)` | 读 | 阶段（来自账本）、门禁快照（production-intent、copy-review）、人工审阅（状态/是否批准/原因）、最终视频、下一步与阻塞、回执列表、账本头、成本 |
| `plan(project)` | 读（dry-run） | plan-first：复用 driver 的允许步骤清单（VIDEO：`host-status`/`preflight-gates`/`produce-video`/`qc-video`/`human-review`；GRAPHIC_TEXT：`preflight-gates`/`produce-graphic`/`human-review`），逐步骤标注 `ready`/`authority` 与**门禁阻塞**；`dry_run: true`、`executed: false`，不写任何文件 |
| `review(project)` | 读 | 人工审阅面板：当前视频/证据是否最新、可否签名、阻塞项、签名方式 |
| `validate(project)` | 读 | 事件链 + ledger 头 + 归档覆盖 + 每个回执信封重算 + operation receipt 哈希与事件一致；返回 `problems` / `unregistered` |
| `ledger(project)` | 读 | 统一账本 |
| `run_stage(project, stage, execute=True)` | 写 | 受门禁执行一个允许步骤（经 `contentops.easel.driver.run_step`：禁止 token、produce 必须 `--mode STRICT`、前置步骤）；门禁不过**拒绝**并写 REFUSED operation receipt |
| `advance(project)` | 写 | 取 `driver.next_step` 执行下一步；无可执行步骤时写一条 `advanced: false` 的 operation receipt 并报告 `waiting_on` |
| `approve(project, reviewer, scores, note, confirm, actor_kind, actor_name)` | 写（人签） | 仅 `actor_kind="human"`；需 `confirm=True`、具名 reviewer、至少一个 score、当前视频字节与质量证据匹配；写 `receipts/human-review.json` 并追加 `decision` 事件 |
| `reject(project, reviewer, reason, ...)` | 写（人签） | 同上，另需 `reason`；状态 `REJECTED`、`production_ready=false` |

**门禁（失败即拒绝，不降级）**：

- `human-review`：`authority=HUMAN_ONLY` → 任何非人路径 `HUMAN_SIGNATURE_REQUIRED`。
- `produce-video`：缺 `receipts/production-intent.json` → `PRODUCTION_INTENT_MISSING`；否则先跑 `python scripts/make_content.py check --project <label>`，非 0 → `GATES_BLOCKED`（附输出尾部）。
- `qc-video`：缺 `final/<slug>.mp4` → `FINAL_VIDEO_MISSING`；另由 driver 校验前置步骤回执。
- `produce-graphic`：缺 `graphic-input.json` → `GRAPHIC_INPUT_MISSING`。
- 未知阶段 → `STAGE_UNKNOWN`。
- `approve`/`reject`：`actor_kind != human` 或缺具名 reviewer → `HUMAN_SIGNATURE_REQUIRED`；缺 `confirm` → `CONFIRMATION_REQUIRED`；审阅非 pending → `REVIEW_NOT_PENDING`；视频字节不匹配 → `REVIEW_STALE`；质量证据不匹配 → `QUALITY_EVIDENCE_STALE`；APPROVE 无 score → `SCORES_REQUIRED`；REJECT 无 reason → `REASON_REQUIRED`。

**Operation receipt**（`contentops.operation-receipt/v1`，写入 `ledger/operations/<op_id>.json` 并追加 `operation` 事件）：

```
schema, operation_id, command, stage, project, actor{kind,name},
input_digest（inputs 规范化 JSON 的 sha256）, inputs, status（OK|FAILED|REFUSED）,
returncode, error{code,detail}|null, result, started_at, finished_at,
previous_operation_sha256（上一条 operation 的 receipt_sha256；首条为 64 个 0）,
receipt（相对路径）, receipt_sha256, production_ready:false, publish_authorized:false
```

**人工签名**：`approve`/`reject` 写回 `receipts/human-review.json` 时保留全部既有绑定（`video_target`/`video_sha256`/`final_identity`/`quality_evidence`），并补 `decision`/`state`/`reviewer`/`reviewed_at`/`scores`/`note`/`production_ready`/`signed_via: workbench-host/v1`/`signature{actor_kind, reviewer, signed_at, previous_review_sha256}`（REJECT 另加 `rejection_reason`）；旧 pending 回执原字节先归档。签名后既有 `current_human_review` 谓词返回 `approved: true`（测试断言）。拒绝路径同样写 REFUSED operation receipt（agent 尝试审批会留下审计痕迹且不改回执）。

### 2.2 接口 / 命令

```powershell
python scripts\workbench.py list
python scripts\workbench.py status  projects\<slug> [--json]
python scripts\workbench.py plan    projects\<slug> [--json]      # dry-run
python scripts\workbench.py validate projects\<slug> [--json]
python scripts\workbench.py ledger  projects\<slug> [--events N] [--json]
python scripts\workbench.py review  projects\<slug> [--json]
python scripts\workbench.py run-stage projects\<slug> --stage produce-video [--dry-run] [--actor agent] [--actor-name <name>] [--json]
python scripts\workbench.py advance   projects\<slug> [--dry-run] [--json]
python scripts\workbench.py approve   projects\<slug> --reviewer "<name>" --confirm --score hook=4 [--note ...] [--json]
python scripts\workbench.py reject    projects\<slug> --reviewer "<name>" --reason "..." --confirm [--json]
python scripts\workbench.py serve     [--port 8790] [--token <token>]     # T6
```

退出码：读命令 0（`validate` 1=有问题）/ 4（HostError）；写命令 0=OK，4=REFUSED/FAILED。`agent_drive.py` 仍接受原参数并在 stderr 提示 deprecated。

## 3. T6 最小 Web 工作台

### 3.1 改了什么

`src/contentops/workbench/web.py`（stdlib `http.server`，无新依赖）：

- `make_server(host, port=0, token=None) -> (ThreadingHTTPServer, token)`、`serve(host, port=8790, token=None)`；启动打印 `http://127.0.0.1:<port>/` 加上 `token` 查询参数（`TOKEN_PARAM = "token"`，`with_token()` 统一拼装）。
- **认证/边界**：仅绑定 `127.0.0.1`；每个请求都要 token（`token` 查询参数、`X-Workbench-Token` 头、`Authorization: Bearer`，或表单隐藏字段），`secrets.compare_digest`；`Host` 头必须是 `127.0.0.1:<port>`/`localhost:<port>`；带 `Origin` 的 POST 必须同源；POST 体上限 32 KiB，仅 `application/x-www-form-urlencoded` 或 `application/json`；响应带 `Cache-Control: no-store`、`X-Frame-Options: DENY`、`X-Content-Type-Options: nosniff`、CSP（无 JS：`default-src 'none'; style-src 'unsafe-inline'; form-action 'self'`）、`Referrer-Policy: same-origin`（`no-referrer` 会让 Chrome 表单 POST 发送 `Origin: null` 而被同源检查拒绝——截图阶段实测发现并修正）。
- **页面**（服务端渲染，无 JavaScript）：
  - `GET /`（带 `token` 查询参数）项目列表：项目、格式、Production、QC、Human review、Waiting on、Next step；链接到看板。
  - `GET /project/<slug>`（带 `token` 查询参数）项目看板：结果横幅、Waiting on / production_ready / publish_authorized / ledger 头与事件数、**Stages 表**、Next step（含 BLOCKED 原因）、Host 命令按钮（Plan (dry-run) / Validate / Advance next stage）、**Human review** 面板（状态/decision/reviewer/视频与证据是否最新/阻塞）与 **Sign APPROVE / Sign REJECT 表单**（reviewer、scores、note/reason、确认复选框）、Receipts 表、最近 10 条 Ledger events。
  - `GET /api/projects`、`GET /api/project/<slug>`（status+review）、`GET /api/project/<slug>/plan|validate|review|ledger`。
  - `POST /api/project/<slug>/<plan|validate|advance|run-stage|approve|reject>`（JSON 或表单）；`POST /project/<slug>/action`（HTML 表单）→ 303 回看板并带 `notice`。
- **UI 只调用 Host**：`_dispatch` 逐命令调用 `host.plan/project_status/validate/advance/run_stage/approve/reject`，与 CLI 完全同一组函数；不直接改文件、不绕门禁。表单 approve/reject 以 `actor_kind="human"` 调 Host，仍需 reviewer 姓名 + 确认框 + scores（或 reason）才通过 Host 的校验。

### 3.2 启动命令

```powershell
python scripts\workbench.py serve --port 8790
# 终端打印: ContentOps Workbench (loopback only): http://127.0.0.1:8790/ 以及本次的 token 查询参数
# 固定 token（仅本机调试）: python scripts\workbench.py serve --port 8790 --token <>=8 字符>
```

也可 `from contentops.workbench import web; server, token = web.make_server(host, port=0)` 在测试线程内起服务。同一命令已写入 `docs/RUNBOOK.md` §5.4.1 与 `docs/RUNBOOK.zh-CN.md` §5.5.1。

### 3.3 截图证据（本机真实浏览器，headless）

用本机 Chrome（Playwright `channel="chrome"`，Chrome 160.0.8195.44，headless，1280×900 视口，整页截图）对临时沙箱项目（`projects/_local/tmp-wb-shot-*`，含 pending review 夹具）执行：打开列表 → 打开看板 → 点看板自己的 “Plan (dry-run)” 按钮 → 填 reviewer “Founder”、勾选确认框、点 “Sign APPROVE”。结果：`console_errors: []`；签名后 `receipts/human-review.json` 为 `APPROVED / APPROVE / Founder / production_ready=true / signed_via=workbench-host/v1`。截图（gitignored，未提交）保存在本机 `.verify-tmp/round12/`：

| 文件 | 内容 | 目检结论 |
|---|---|---|
| `01-project-list.png` | 项目列表（30 项，含沙箱项目） | 表格完整、列对齐、无溢出；徽章颜色区分 PASS/WARN/FAIL/MISSING |
| `02-project-board.png` | 待审批看板 | Stages 表、Next step 含 `BLOCKED PRODUCTION_INTENT_MISSING`、两个签名表单（reviewer/scores/note/确认框）齐全；表单标签在控件上方，无截断 |
| `03-board-after-plan.png` | 点 Plan 后 | 顶部出现 `Result: plan: dry-run ...` 横幅；页面未写任何 ledger 文件（dry-run） |
| `04-board-approved.png` | 表单签名后 | `Result: approve: OK decision=APPROVE reviewer=Founder`；Waiting on `APPROVED`；production_ready `True`、publish_authorized `False`；review 行 `APPROVED`；Ledger events 显示 `decision → operation → checkpoint`；签名表单消失并提示无待签审阅 |

目检时发现并修正的两处问题：① `Referrer-Policy: no-referrer` 导致 Chrome 表单 POST 发 `Origin: null` 被同源检查拒绝（改 `same-origin`）；② 不可签名时“无待签审阅”提示重复出现两次（改为只出现一次）。

## 4. 测试与门禁结果（本机，2026-12-31）

| 命令 | 结果 |
|---|---|
| `python tests/test_project_ledger.py`（新，T4） | 14/14 通过（注册表 7 schema + 文件名回执 + 未注册 fail-closed；信封摘要/状态/哈希/成本/篡改；build 只读与阶段聚合；refresh 归档与 no-op；覆盖留档 `receipt_superseded` + 旧字节可读；事件链篡改/损坏检测；verify 过期与缺归档；CLI show/events/refresh/verify；越界项目拒绝；driver 常量不漂移） |
| `python tests/test_workbench_host.py`（新，T5） | 22/22 通过（只读命令不写盘；human-review 拒绝并写 operation receipt；未知阶段；produce 被 intent 与 `make_content check` 双重门禁；允许步骤执行 + operation receipt 哈希链；qc 需 final 视频；dry-run 不写；advance 执行/被门禁拒绝/无可执行时报告 waiting；agent 不能审批且不改回执；confirm/scores/证据校验；human APPROVE 签名后 `current_human_review` 为真、旧回执归档、decision 事件、validate 通过、重复签名被拒；REJECT；operation 篡改被 validate 发现；CLI plan/status/validate/approve；`agent_drive.py` 仍工作且打印 DEPRECATED） |
| `python tests/test_workbench_web.py`（新，T6） | 15/15 通过（仅绑 127.0.0.1；页面/API 需 token；错误 token 401；异源 Origin 403；未知项目 404；未知命令 409；超长/坏 JSON 400；列表页/看板页内容；表单动作走 Host 且 plan 不写盘；Web approve 缺 confirm 被拒且回执不变；带 reviewer+scores+confirm 经 Host 签名成功；Web reject；错误 token 不写；签名后 validate 通过） |
| `python tests/test_agent_driver.py` | 32/32 ok（driver 行为未变） |
| `python scripts/run_ci_tests.py --verify-coverage` | 215/215 套件已登记（新增 3 个 standalone 套件） |
| `python scripts/dev_check.py` | 12/12 通过（repo_policy、repo_secrets、untracked_projects、subprocess_policy、skill_references、docs_check、i18n_check、doc_freshness、branch_registry、governance_ledger、basic_tests、whitespace） |
| `python scripts/check_receipt_secrets.py` | PASS（0 new） |
| `python scripts/check_repo_secrets.py` | PASS（1551 tracked files, 0 violations, 107 allowlisted） |
| `gh pr checks 559`（run `52942873533`，提交 `b4696a22`；随后的报告文字提交 `65f5b888` 在 run `52943628248` 同样三项全绿） | Repo policy checks pass（19 s）；Tests (ubuntu-latest) pass（2m33s）；Tests (windows-latest) pass（4m36s） |

**CI 首跑失败与修正（如实记录）**：首个提交 `982de901` 的 CI 三项全红——`repo-secrets`（本地 dev_check 跑时新文件尚未 tracked，故未扫描到）报 16 处 `credential_url`：`web.py` / `test_workbench_web.py` / 本报告里把 token 直接拼进 URL 查询串的字面写法（仓库密钥门禁把 URL 查询串里的 token 参数视为凭据形状，与真实密钥无关）。修正为 `web.py` 内 `TOKEN_PARAM = "token"` + `with_token()` 统一拼装链接、文档改写为“`token` 查询参数”；`check_repo_secrets.py` 本地复跑 PASS 后推送 `b4696a22`，CI 三项转绿。没有给门禁加白名单。

**真实 CLI 冒烟（非 mock，临时沙箱项目，已清理）**：`workbench.py plan` → `dry_run=true`、`next=produce-video`、阻塞 `PRODUCTION_INTENT_MISSING`；`workbench.py run-stage --stage host-status` 真实执行 `scripts/easel_host.py status` → 该命令在本机返回 4（`HOST_BLOCKED`，Easel 运行时未就绪），Host 如实记录 `FAILED` 并写 driver 回执 + operation receipt；`run-stage --stage human-review` → `REFUSED / HUMAN_SIGNATURE_REQUIRED`；`validate` → `ok=true`（1 receipt / 2 operations / 3 events）；`project_ledger.py events/verify` → 事件 `operation, checkpoint, operation`，`verify ok=true`。

## 5. 交付物清单

- 新增：`src/contentops/ledger/{__init__,receipts,events,project_ledger}.py`、`src/contentops/workbench/{__init__,host,web}.py`、`scripts/project_ledger.py`、`scripts/workbench.py`、`tests/test_project_ledger.py`、`tests/test_workbench_host.py`、`tests/test_workbench_web.py`。
- 修改：`scripts/agent_drive.py`（deprecated 标记）、`config/ci/test-suites.json`（登记 3 个新套件）、`docs/RUNBOOK.md` + `docs/RUNBOOK.zh-CN.md`（§5.4.1 / §5.5.1 工作台命令与 deprecated 说明）。
- 未改：任何既有回执写入方、任何既有测试、`.runtime/easel/`、`Easel/`。

## 6. 仍 `NOT_RUN` / 未做 / 已知限制

- **T7（证据/权利账本草图 + 素材闭环）、T8（合规门禁 + 安全区 + 标题/封面先行）、T9（48h 数据回流）**：本轮未做，`NOT_RUN`，接手点见 §7。
- **Host 驱动真实完整生产链**：T5 的 `run_stage produce-video / qc-video` 在本轮以 mock runner 与门禁桩验证（单元测试）；未在真实项目上用 Host 跑完一次 `advance` 全链（Round 11 已用 `make_content run` 真跑 E2E，Host 只是在其外包同一 driver 步骤）。真实 `run-stage host-status` 已真跑但结果为 `FAILED`（`easel_host.py status` 在本机返回 4 = HOST_BLOCKED）。
- **Web 工作台的浏览器端自动化**：截图脚本在 gitignored `.verify-tmp/round12/`（依赖可选 `playwright` + 本机 Chrome），未提交为 CI 套件；CI 覆盖是 `test_workbench_web.py` 的 HTTP 层测试。
- **Web 认证强度**：回环 + 启动随机 token（或 `--token`）为本轮的最小认证；无用户账户/会话/CSRF token（同源 Origin + 隐藏 token 字段 + `Host` 头校验），未做多用户或远程访问。
- **账本与既有写入方的自动联动**：现有脚本写回执后不会自动 refresh 账本；`status`/`ledger show` 始终实时推导，`ledger.json`/事件在 `refresh` 或 Host 写命令时落盘。未修改既有写入方以保持兼容。
- **真实 1024 录屏 / 真实 ASR / HyperFrames 实跑 / 付费 provider / 发布 / 人审**：同 Round 11，均未在本轮发生；`production_ready` 只有具名人工签名才为真，`publish_authorized` 恒为 `false`。
- **GitHub CI**：代码提交 `b4696a22` 与报告文字提交 `65f5b888` 的 `gh pr checks 559` 均三项全绿（见 §4）；本报告若再有文字修订，仅需 docs/whitespace 类检查保持通过。

## 7. T7–T9 接手点

- **T7 证据/权利账本草图 + 素材闭环**：把 Evidence/Rights ledger 纳入同一项目账本——为 `contentops.source-permissions/v1`、`contentops.media-rights/v1`、`contentops.evidence-pack/v1`、`contentops.material-needs/v1` 增加 `ReceiptKind`（`stage="intent"`/`"steps"`），或在 `ledger` 增加 `rights` 汇总段；`material-needs.json` 生成器可挂在 Host 的新命令（如 `prepare-materials`，dry-run + 门禁）并以 operation receipt 记录；`media_use` 本地锁放开仍走其既有校验，不要绕 Host。
- **T8 合规门禁 + 安全区 + 标题/封面先行**：在 Host 增加 `compliance` 读命令与 `review` 面板的合规区块；DNA `margin_v` 阈值变更需先与 DNA 作者确认（A4 待拍板）；标题/封面先行可在 `plan` 的 S0/S2 阶段加前置门禁（brief 必带 `hook_formula`、标题、封面文案），失败即拒绝并写 REFUSED operation receipt。
- **T9 数据回流**：新增只读导入命令（例如 `record-metrics` 写 `ledger/events.jsonl` 的 `metrics` 事件 + 归档原始 CSV 到 `ledger/archive/`），继续沿用 append-only 事件链与 `operation` 回执；48h 指标（3s 留存/完播/评论词）进入 `ledger` 的 `metrics` 段而不是覆盖旧值。
- **T4/T5 可扩展点**：`ledger/receipts.py` 的 `KINDS` + `_state_and_ok` 是新回执 schema 的唯一登记处；`workbench/host.py` 的 `_stage_blockers` 是新增门禁的挂点；`workbench/web.py` 的 `_dispatch` 是新增 Web 命令的挂点（只允许调用 Host 方法）。

## 8. 再触发复核（Round 12 提示词在 head `bdba92db` 之后复跑，2027-01-01）

- **触发情况**：Orca 自动化再次以「Round 12 · 工作台核心：T4 ledger/schema 收敛 + T5 Project Host/CLI + T6 最小 Web 工作台」触发本 worktree（触发快照写的 head `a66d5c45` 是 Round 11 之前的旧 head）。分支当时已在 Round 15 收尾（`bdba92db`），且其他并行触发的轮次复核已在其上追加提交（`49691619`、`ddf8dc21`、`efef76a7`、`f37dd78e`、`ee7f963e`、`870790bc`）。T4/T5/T6 已在本分支 `982de901` 交付（其后的 `b4696a22`/`65f5b888`/`0dc28f8e` 为密钥形状修正与报告记录），T7–T9 已在 Round 13 `5a0c22b2` 交付。**本轮没有重做 T4/T5/T6**；做的是当前 head 的复核，期间发现并修复了 T6 Web 工作台的一个真实缺陷（见下）。
- **head 复核（2027-01-01，本机 Windows / Python 3.13）**：

| 检查 | 结果 |
|---|---|
| 交付物在位（`src/contentops/ledger/{receipts,events,project_ledger}.py`、`src/contentops/workbench/{host,web}.py`、`scripts/workbench.py`、`scripts/project_ledger.py`、3 个测试套件） | 齐全 |
| `config/ci/test-suites.json` 登记 `test_project_ledger.py` / `test_workbench_host.py` / `test_workbench_web.py` | 3 条均在 |
| `python tests/test_project_ledger.py`（T4） | 14/14 OK |
| `python tests/test_workbench_host.py`（T5） | 22/22 OK |
| `python tests/test_workbench_web.py`（T6，修复后） | 15/15 OK，连续 3 次运行全部 OK |
| `python scripts/check_repo_secrets.py` | PASS（1642 个已跟踪文本文件，0 违规，107 白名单） |
| `python scripts/dev_check.py` | 12/12 PASS（exit 0，83.85 s） |

- **发现并修复的 T6 缺陷（`src/contentops/workbench/web.py` + `tests/test_workbench_web.py`）**：
  - **症状**：`tests/test_workbench_web.py` 在本机 Windows 间歇失败。先是 `test_oversized_or_malformed_bodies_are_refused` 报 `ConnectionAbortedError [WinError 10053]`（5 次运行里 3 次失败）；机器负载高（同机 40+ 个并行 python 进程）时 `GET /api/projects`、`GET /` 报 `TimeoutError`，服务端日志出现向已断开客户端写响应的 `ConnectionAbortedError`。当时该 head 的 GitHub CI 三项是绿的——这是低频竞态，不是每跑必现。
  - **根因 1（服务端真实缺陷）**：`do_POST` 在 `Content-Length` 超过 `MAX_BODY`（或缺失、≤0、非数字）时不读取请求体就直接回 `400 INVALID_LENGTH`，随后关闭连接；客户端此时仍在写 32 KiB+1 的请求体，Windows 上带未读数据 close 会发 RST，客户端拿不到 400 而收到连接中止。`HOST_REFUSED` / `ORIGIN_REFUSED` 两个 403 分支同样在未读请求体时回包。**修复**：新增 `_declared_length()` 与 `_drain_body()`（`web.py:423`、`web.py:430`），在回绝前按声明的 `Content-Length` 做**有上限**的排空（`DRAIN_LIMIT = 1_048_576`、`DRAIN_CHUNK = 65_536`，`web.py:39`）；`_read_body`（`web.py:447`）在超限分支先排空（`web.py:452`）再回 `400 INVALID_LENGTH`，`do_POST` 的两个 403 分支（`web.py:481`、`web.py:484`）同样先排空。对外语义不变：仍回 `400 INVALID_LENGTH`，缺失/≤0/非数字的 `Content-Length` 走同一路径；声明长度大于 `DRAIN_LIMIT` 的请求只回绝不排空（保持有界，不按对方声称的长度无限读）。**测试加强**：`tests/test_workbench_web.py:184` 的超限 POST 连续重复 5 次，并断言 `DRAIN_LIMIT >= MAX_BODY + 1`。修复前该用例 5 次运行失败 3 次；修复后连续 4 次通过，整套件随后连续 3 次 15/15。
  - **根因 2（测试夹具超时过紧）**：`list_projects()` 对 30 个项目逐个算 `project_status`（含 evidence-rights 资产摘要与 driver 主机探测），本机实测 1.5–7.3 s（cProfile：`build_ledger` 1.27 s，其中 `build_evidence_rights` 1.0 s；`driver.build_plan` 0.95 s，其中 `detect_hosts`→`shutil.which` 0.58 s）；测试客户端 15 s 超时在并行负载下会误报超时。**修复**：`tests/test_workbench_web.py:134` 客户端超时 15 s → 60 s（只改测试夹具，不改产品语义）。
  - **已知性能限制（本轮不改）**：`ProjectHost.list_projects()` 是同步全量投影，每个项目都重算 plan（`detect_hosts` 反复 `shutil.which`），本机 30 个项目首屏要等 1.5–7 s。后续可做进程内主机探测缓存或列表专用的轻量投影；本轮为控制范围未动 `driver.py`。
- **工作区卫生**：本次复核期间，其他 Orca 复核代理在同一 worktree / 同一分支并发提交并改动工作区文件（`scripts/easel_host.py`、`scripts/render_cards.py`、`projects/e2e-*/...`、`research/animation/2026-12-31-cleanup-final.md` 等 20+ 个路径；`runtime/easel-workbench-frontend-build.json` 的未提交改动在复核途中已被其他代理还原）。本节的提交**只包含**三个路径：`src/contentops/workbench/web.py`、`tests/test_workbench_web.py`、本报告；其余工作区改动不属于本轮，未暂存、未提交。第一次 `dev_check.py` 的 2 项失败（`repo_secrets` 指向 `tests/test_minimax_speech.py` 的临时状态、`untracked_projects` 指向并发代理测试留下的 `projects/tmp0prifvod/`）都是并发写入造成的瞬时状态；复跑后 `check_repo_secrets.py` PASS、`dev_check.py` 12/12 通过。
- **仍 `NOT_RUN`（与 §6 一致或更新）**：未重跑浏览器截图（Round 12 §3.3 的截图证据来自当轮本机 Chrome headless，`.verify-tmp/round12/` 为 gitignored 本机产物）；未用 Host 在真实项目上跑完整生产链（仍为 mock runner + 门禁桩的单测）；未调用付费 provider；未发布；未签署真实人审（测试夹具的签名只发生在 `projects/_local` 的临时目录里并在 tearDown 删除）；`production_ready` 仅在具名人工签名的回执里为真、`publish_authorized` 恒为 `false`。
- **CI（推送后的实际观测）**：本轮提交 `78d24e9a` 已推送到 PR #559（`e65fb1bf..78d24e9a`）。推送后分支上多个并行触发代理持续追加提交，GitHub CI 每次新推送都会取消上一轮 run（`52998618122`、`52999195138`、`52999376499` 等均为 cancelled）。其中 run `53000993913`（head `79cba2cd`）的 `Repo policy checks` **通过**（文档新鲜度已由 `f283834f` / `08336e1f` 修复）；`Tests (ubuntu-latest)` 失败于 `tests/test_doc_sync.py` 与 `tests/test_honest_test_reporting.py` —— 两处都因另一代理的 `docs/CURRENT-STATE.md` 2027-01-01 快照丢失了 `main @ fa527ff5` 基线行，与本轮三个路径的改动无关；该回归已由 `de120019` 修复，本机复跑这两个套件 31/31 与 19/19 OK。写入本节时最新 head 为 `de120019`，其后并发代理停止推送，run `53002787574`（head `75c66e46`，含本节全部改动）三项全部通过：`Repo policy checks`、`Tests (ubuntu-latest)`、`Tests (windows-latest)` 均 success。
