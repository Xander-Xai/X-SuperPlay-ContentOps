---
status: experiment
canonical: false
issue: "#251"
date: 2026-12-31
---

# R3 初步结论（子代理受宿主 hook 限制，全文重跑见 R3-agent-web-workbench-architecture.md）

> 原始子代理 stdout 归档（2026-12-31），供交叉核对。官方数字来自子代理经 WebFetch 查询 api.github.com 的结果。

[claude-code:unrecognized_model] {"model":"DeepSeek-Flash[1m]","query_source":"agent:builtin:general-purpose"}

**摘要（事实已用一手来源核实）**
1. 上游 Easel v0.3.0（本机只读 pin 快照，与 GitHub raw@`bb3c8ff` 交叉验证）：`web/app.py` 单文件 FastAPI，`uvicorn.run(host="0.0.0.0")`，60+ 路由；`/api/chat/stream` 把一轮分派给 5 种底座 `api` / `openclaw`(gateway 或 CLI) / `opencode`(ACP) / `codex`(app-server) / `acp`，**无自研 LLM loop**。会话三层：`sessions/harness/<sha256>.json` 原生 ID、每轮快照、`sessions/jobs/<turn_id>.jsonl`（SSE 可回放）；`/api/chat/stop` 终止（Codex `turn/interrupt`、ACP `session/cancel`），**无自动重试**；技能只是 `SKILL.md` 文本，无工具注册表；React 19 页面为 Dashboard/Chat/Skills/Outputs/Accounts/Profile/Publish/Trends/Ideas/Calendar/Breakdown/Settings，**无时间轴/审批 UI**。
2. `.env`/gateway/spend 根因：harness 子进程 `env={**read_settings(ENV_FILE), **os.environ}`（`app.py:2979`）；`/api/skills`、`/api/status` 经 `get_skills()→_read_env()`；`direct_api` 用 `EASEL_DIRECT_API_KEY` 真调用。安全启用真实 Agent 需：每 project cwd、子进程 env 白名单、默认拒网、命名工具白名单、`paid_lease` 预算、人审/发布隔离、结构化 receipt——上游均不满足（仅 Codex `workspaceWrite+networkAccess:false` 有雏形）。
3. GitHub（2026-12-31 经 api.github.com）：MCP `python-sdk` MIT 25.3k★（统一协议层）、`claude-agent-sdk-python` MIT 8.9k★（可选内核：`permission_mode`/`allowed_tools`/hooks/in-process MCP）、LangGraph MIT 47.1k★（`interrupt()`/checkpointer，当前不建议）、`opencode`→`anomalyco/opencode` MIT 238k★、`openai/codex` Apache-2.0 140.8k★（app-server RPC）、ComfyUI GPL-3.0 154k★（只借节点图/`/prompt` 思路）、Hatchet MIT/Temporal MIT（不引入）、`@remotion/player` 为**自定义商业许可**（非 MIT）、MoneyPrinterTurbo MIT（Streamlit+FastAPI:8080 轮询）、huobao-drama CC BY-NC-SA（SQLite+Mastra）。

**推荐选项 B（自建轻量 Web 工作台，只复用上游渲染/技能），理由 3 点**
1. 与 AGENTS 规则 5/6 零冲突：不动上游源码、不变 pin，也不引入 AGPL `gzh-design`。
2. 上游没有 Approval/Stage 模型且继承 `.env`，A（复用上游 React 壳）和 C（放开 guard 代理）等于自建安全面，风险更高。
3. 成本最低：统一 Job/Stage/Artifact/Approval 模型 + 四类权限（READ/PRODUCE/SPEND_REQUEST/HUMAN_ONLY）+ MCP 工具层，可先让三种驱动共用现有离线 API 跑通；A/C 留作后续 ADR。
