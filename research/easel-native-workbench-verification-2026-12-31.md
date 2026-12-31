---
status: experiment
canonical: false
issue: "#251"
date: 2026-12-31
---

# 原生 Easel v0.3.0 工作台上线与内核实测记录（2026-12-31）

## 1. 定位与方式（按 Founder 最新指令）

- **Easel 在本项目中是工作台，不是渲染引擎**；工作台**直接使用上游 Easel v0.3.0 原生实现**（`web/app.py` 的 FastAPI + `web/frontend/dist` React 前端 + `easel/harnesses/`），**不自建替代工作台后端或前端**。
- 上游源码保持只读未修改：在 worktree 的 `.runtime/easel-v030/`（gitignored）运行从本机已验证 pinned 副本（commit `bb3c8ff0463f36c202454d74171682ba6e470cb1`）用 `robocopy` 本地恢复的运行时副本。
- 仓库内新增的唯一启动入口 `scripts/easel_workbench.py` 只是**薄 loopback 启动器**：拒绝 `0.0.0.0`（上游 `__main__` 默认绑 `0.0.0.0`），设置 cwd 与 `sys.path` 到 `.runtime/easel-v030`，用 `importlib` 加载未修改的上游 `web/app.py` 的 `app` 对象并以 `uvicorn.run(..., host="127.0.0.1")` 启动。

## 2. 最小运行依赖（不装任何本地离线模型）

- 本机已有 `fastapi 0.162.0`、`uvicorn 0.54.0`、`pydantic 2.13.4`；上游 `pyproject.toml` 要求 `sse-starlette>=2.1,<4`，本机原有一份异常/不兼容的 `5.0.1`（`import sse_starlette` 报 `ModuleNotFoundError`），已按上游范围安装为 `sse-starlette 3.8.0` 并实测 import 正常。
- **未安装** `faster-whisper`、`torch`、`kokoro` 等任何本地离线模型依赖。
- 加载上游原生 `web.app` 成功：`app.routes` 共 **73** 个原生路由。

## 3. 真实 HTTP 与 UI 资产实测（`127.0.0.1:7864`）

以 `--runtime auto`（不在环境里固定 `EASEL_AGENT_RUNTIME`，因此上游不会把底座锁死在启动环境，设置页可以正常切换）启动后实测：

| 请求 | 实测状态码 | 实测关键结果 |
|---|---|---|
| `GET /` | 200 | 返回上游 React `index.html`（2164 字节） |
| `GET /api/status` | 200 | `runtime="openclaw"`（初始），`skills` 列表长度 **114**，`personas` 长度 **2**（读取上游 2 个账号人设），`gateway=false`（OpenClaw 网关守护进程当前未运行） |
| `GET /api/settings/harness` | 200 | `agents` 列表里 `opencode`、`openclaw`、`codex` 的 `installed` 均为 `True` |

## 4. Agent 内核实测（真实模型往返，非夹具）

本机已装 `openclaw` CLI（`OpenClaw 2026.10.5`，`~/.openclaw/openclaw.json` 与 `~/.openclaw-easel/openclaw.json` 均存在）；因为当前 OpenClaw 网关守护进程未在运行（`gateway=false`），本次先实测原生可用的 **OpenCode ACP** 内核：

1. 通过**原生** `POST /api/settings/harness`（带同源 `Origin`）切换到 `opencode`：返回 200，`runtime="opencode"`，`locked=false`（未锁死，可随时在 UI 切回 OpenClaw）。
2. 纯文本最小自检 `POST /api/chat/stream`（prompt 要求只回复 `OK`）：
   - 返回 200 `text/event-stream`；总耗时 **17.39 秒**；
   - 通过原生断线恢复接口 `GET /api/chat/last/selftest-20261231b` 拿到最终快照：
     `{"status": "done", "text": "OK", "turn_id": "turn-selftest-2", "runtime": "opencode", "clean_end": true, "stop_reason": "completed"}`；
   - `GET /api/chat/jobs/turn-selftest-2/stream` 重放出 **32 条带递增 id 的真实 SSE 事件**（`thinking` 推理流 → `token: "OK"` → `done: {"sessionKey": ...}`）。注：sse-starlette 3.8 的 SSE 分隔是 `\r\n\r\n`。
3. 真实工具执行自检 `POST /api/chat/stream`（要求只运行只读命令 `python -c "print(123+456)"`）：
   - 耗时 **16.49 秒**；收到原生 `activity` 事件：`"⏳ 已收到，正在唤醒 agent…"`、`"工具：bash pending"`、`"工具：python -c \"print(123+456)\" in_progress"`、`"工具：python -c \"print(123+456)\" completed"`，随后 `token: "579"` 与 `done`。
   - 证明工作台内的 Agent **真的能调工具执行命令**，而不只是文本聊天。

## 5. 复现与使用方式

在装有 pinned `.runtime/easel-v030` 和上述三个 Web Python 依赖的 worktree 根目录：

```text
python scripts/easel_workbench.py status
python scripts/easel_workbench.py serve --port 7864 --runtime auto
```

然后浏览器打开 `http://127.0.0.1:7864`：在原生 Settings 面板可在 `opencode` 与 `openclaw` 之间切换（切回 OpenClaw 前需先让 OpenClaw 网关守护进程运行，否则 `gateway=false`）。

## 6. 边界与未验收项

- 离线测试：`tests/test_easel_workbench_cli.py`（loopback 强制、非 loopback 拒绝、`--runtime auto` 不污染/不残留环境变量、`status` 不泄露宿主绝对路径）。
- **NOT_RUN**：本轮只做了对话与单条只读命令自检；工作台里的 Agent 执行 ContentOps 完整视频生产链（调用仓库主链脚本出成片）以及 OpenClaw 内核在网关运行后的真实对话验收仍标 `NOT_RUN`。上游 `/api/publish` 等平台发布接口属于上游原生代码的一部分，本次没有在真实平台账号上调用或发布任何东西。
