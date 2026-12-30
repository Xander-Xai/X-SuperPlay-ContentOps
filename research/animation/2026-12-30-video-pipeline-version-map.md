---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-30
---

# 视频线版本梳理：为什么 M5 端到端成片不如 Codex 那批片

> 回答两个问题：现在是不是有多个版本？为什么 2026-12-30 的 M5 端到端成片看起来比 Codex 的 v4.1/v4.2 差。
> 事实来源：工作树/分支/PR 盘点、`D:\AI-Outputs\X-SuperPlay-ContentOps\2026-12-30\` 文件清单、`receipts/{compose,motion-stage,m5-preflight}.json`、两帧截图目检。
> 2026-12-30（Asia/Shanghai）。

## 0. 一句话

是有多条并行的"版本"，但它们不是同一条链的版本迭代，而是**两条不同的生产路线 + 多个引擎 + 多个分支/工作树 + 多个项目数据**并存：

- **Codex 的 v4.x 成片**：隔离的 Remotion / PIL 手写脚本，绕开 M5；
- **刚跑通的 M5 端到端成片**：M5 主链 + Huashu Art Motion 1.2.0 自动白板动效 + SAPI 旁白 + 冻结 Easel 合成，而且用的是一份 **2026-11-17 的旧诊断 fixture**（`projects/e2e-p2-fi-video`）。

两者内容、引擎、画面语言、旁白、时长全不同——**画面更差是必然的，不代表 M5 退化了**。

## 1. 两条路线（造成"画面不如之前"的直接原因）

| | Codex v4.x（1024 v4.1 / future v4.2） | 本轮 M5 端到端（`e2e-p2-fi-video`） |
| --- | --- | --- |
| 来源 | `D:\AI-Outputs\X-SuperPlay-ContentOps\2026-12-30\x-superplay-1024-edit-continuity-v4.1-tagged-*.mp4`、`x-superplay-future-intelligence-fifo-v4.2-evidence-*.mp4` | `projects/e2e-p2-fi-video/final/e2e-p2-fi-video.mp4`（副本 `...M5-end-to-end-2026-12-30.mp4`） |
| 生成方式 | 隔离 spike：Codex 手写 Remotion/PIL+FFmpeg 脚本 | M5 主链：`scripts/m5_production.py` |
| 引擎 | Remotion（隔离，未走冻结 Easel） | Huashu Art Motion 1.2.0（`huashu-art-motion`，`y3_whiteboard` 自动白板）+ 冻结 Easel v0.3.0 合成 |
| 旁白 | SAPI Kangkang 男声 | SAPI Huihui 女声（`windows_sapi`） |
| 时长 | 25.4s / 30.4s | **100.03s**（14 句） |
| 内容 | 1024「同源导出，只改取景」/ 未来智能「FIFO 排队」 | 2026-11-17 的旧 fixture 文案「三类镜头、选题→分镜→渲染」 |
| 画面 | 深色网格 + 双面板 + 时间轴 + 章节条 + 高对比薄荷绿（截图目检） | 深灰底 + 蓝色手绘勾/叉 + 小字 + 大字幕（截图目检，`y3_whiteboard` 白板感） |
| 视觉门槛 | 没走 M5 → 未过 visual gate | visual gate WARN yellow（`fast_ratio 0.0458`, `longest_still_s 5.67`），QC WARN |

## 2. 引擎/后端有多个版本（并存且可切换）

| 名称 | 位置/版本 | 现状 |
| --- | --- | --- |
| Easel v0.3.0 | `.runtime/easel-v030`（commit `bb3c8ff`），`runtime/easel-pins.json` active | 生产合成器（`assemble_easel.py`）；本轮工作树里是我从 `D:\Work\hf-eval-easel-worktree\.runtime\easel-v030` 拷入的（其他 worktree 的 `.runtime` 是空目录） |
| Easel v0.2.1 | `.runtime/easel`（rollback） | 历史回滚树；旧 `compose.json` 里的 `easel@v0.2.1:skills/openclaw/...` 就是它 |
| Huashu Art Motion | 本机 1.2.0（`huashu-art-motion` / `huashu-motion` 两个 backend 名） | M5 motion 阶段用；本次 14 镜 |
| Remotion | `runtime/remotion.lock.json` 4.0.551 | Codex 隔离片用它；也在 `MOTION_CHOICES` 里（本轮加入） |
| Manim / Motion Canvas | `runtime/manim.lock.json`、`runtime/motion-canvas.lock.json` | `CLIP_BACKENDS` 一员，可选 |

## 3. 分支 / PR / 工作树（多条并行）

| 分支 | 位置 | 说明 |
| --- | --- | --- |
| `main` | `wobbegong` worktree | 22e030e1 |
| `Xander-Xai/repo-delivery-readiness-audit` | PR #551（Draft） | #550 T1 DNA/prompt 放宽、v4.1、吸收等；`f1371cf1` |
| `feat/550-round2-material` | PR #559（Draft） | 基于 #551 分支：Codex round-2 + 本轮接线提交（`ac335cf9` → `34a5ef01` → `3c2f44be`） |
| `feat/reference-replication-loop-clean` | `osprey` worktree（PR #564） | 参考复刻闭环（`41d76e90`）+ 我写的审计/调研文档 |
| `feat/video-reviewed-platform-chain` | PR #423（Draft，旧） | 更早的视频平台链 |
| 本地 `feat/550-round2-wiring` | `D:\Temp\AI-Agents\claude\round2-wiring-wt` | 实际开发/跑 M5 的 worktree；推送目标 = `feat/550-round2-material` |

另有多条非 PR 分支（`Xander-Xai/closeout-*`、`feat/423-*`、`chore/merge-strategy-*` 等）与多份 worktree。

## 4. 成片文件（都在 `D:\AI-Outputs\X-SuperPlay-ContentOps\2026-12-30\`）

- **1024 演进**：`v1-ab` → `v2-focus` → `v3-linear` → `v4-fixed-viewport` → `v4.1-tagged` → `v5-evidence`
- **未来智能演进**：`v2-timeline` → `v3-audio-first` → `v4-evidence` → `v4.1-evidence-timing` → `v4.2-evidence`
- **T5 字幕高亮对照**：`550-t5-control` / `550-t5-word-highlight` / `550-t5-native-highlight`
- **M5 端到端**：`e2e-p2-fi-video-M5-end-to-end-2026-12-30.mp4`（本轮）
- Codex 原始导出的更早版本在 `D:\Temp\AI-Agents\codex\2026-12-30-550-render\`、`...-550-1024\` 等

## 5. 项目数据（多份，互不相通）

| 项目 | 状态 |
| --- | --- |
| `projects/x-superplay-1024` / `x-superplay-future-intelligence` | 只有 `easel.yaml` + preflight 回执，**没有 sources/assets.json** |
| `projects/e2e-1024-edit-evidence` / `e2e-fi-fifo-evidence` | round-2 新证据项目：`material-needs.json`、`capture-plan.json` 简报、1 个 `REAL_DOCUMENT` 资产；**没有完整 script** |
| `projects/e2e-p2-fi-video` | 2026-11-17 旧诊断 fixture（14 句 / 100s）；本轮端到端就跑的它 |
| 其它 `e2e-*`、`m5-*` | 各自独立的历史 fixture |

## 6. 结论与建议

1. **不是"链路不稳定"，是两条路线并行 + 多版本并存**：Codex v4.x 是绕开 M5 的隔离产物，M5 端到端跑的是另一个旧 fixture 和另一套引擎（Huashu 白板 vs Remotion 手写）。
2. 要让 M5 端到端产出"Codex 那种品质"，需要：
   - 把 Codex 的视觉规则/分镜（v4.1/v4.2 的深色网格 + 面板 + 时间轴 + 章节条）落成 M5 里可复用的 motion backend / 分镜模板（不是只在隔离脚本里）；
   - 让账号项目（`x-superplay-1024` / `x-superplay-future-intelligence`）真的具备 `sources/assets.json`、`script/`（现在为空），并给它们跑 M5；
   - 选对 backend：`huashu-art-motion` 自动白板动效 ≠ 好画面；或走 Remotion backend（本轮已加入 `MOTION_CHOICES`）。
3. 现存多版本文件本身无害，但**验收要说清楚是哪条路线的哪个版本**（建议以 SHA + 路线标注，例如 "M5/e2e-p2-fi-video" vs "isolated/Remotion/1024-v4.1"）。
