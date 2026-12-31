---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 4 补测 · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 4（补测）：CI 修复、未渲引擎补测、消融/对照与 360px 盲评（2026-12-31）

> 口径：沿用 [解耦实验设计](2026-12-31-decoupling-experiment-plan.md) 的规则与评分标准；前序记录为 [Round 1](2026-12-31-round1-decoupling-engine-report.md)、[Round 2](2026-12-31-round2-decoupling-report.md)、[Round 3](2026-12-31-round3-final.md)、[Audit 1](2026-12-31-audit-round1.md)、[Audit 2](2026-12-31-audit-round2.md)。本轮所有实测均为 2026-12-31 在本 worktree `feat/550-round2-material` 完成；未做的写 `NOT_RUN`，不推测、不伪造。所有成片/样片仍是**内部实验样本**：`production_ready: false`、`publish_authorized: false`、`human_review: NOT_RUN`。交付目录：`<OUTPUT_ROOT>/X-SuperPlay-ContentOps/2026-12-31/550-round4/`；过程文件：`<WORKTREE>/.scratch/spikes/round4/`（gitignored）。

## 0. 本轮总览（逐项）

| # | 项目 | 方法一句话 | 结论 |
|---|---|---|---|
| A1 | PR #559 `Repo policy checks`（repo-secrets） | 去掉 Round 3 报告里唯一的 Windows 反斜杠输出路径 | **PASS** |
| A2 | PR #559 `Tests (windows-latest)`（charmap） | `engine_render._emit` 输出前把 stdout 设为 UTF-8 | **PASS** |
| A3 | PR #559 `Tests (ubuntu-latest)`（EVIDENCE_MISSING） | 依赖本机 gitignored 素材的测试在素材缺失时 SKIP | **PASS** |
| A4 | 推送后 CI | `gh pr checks 559` | **PASS**（3/3，head `a9bb013d`） |
| B1 | Huashu Art Motion 1.2.0 实渲 | 同题材两个参数化片段（y3 白板 / t3 柱图）实渲 + 指标 + 360px | **PARTIAL** |
| B2 | Manim 0.22.1 | 查找可用 venv/解释器 + preflight | **NOT_RUN** |
| B3 | Easel v0.3.0 作为合成器 | 用外部已验证 worktree 的 v0.3.0 树对 Round 3 纯画面+旁白真实合成 | **PARTIAL** |
| B4 | HyperFrames 导入锁 0.8.222 vs 实渲 0.10.75 | 契约代码 + 测试夹具 + 真实产物逐项对 | **FAIL（契约层）** |
| B5 | Motion Canvas 3.17.2 | 复核 probe 与上游 headless 状态 | **NOT_RUN（结论保持）** |
| B6 | Huashu Motion 0.3.1 | 复核 probe、工具链与授权门 | **NOT_RUN（结论保持）** |
| C1 | 同引擎版式消融 | 同一 FI spec 只把 stage/panel 上下对调 | **PASS** |
| C2 | 同引擎节拍消融 | 同一 FI spec 去掉每句状态线与模型时钟 | **PASS** |
| C3 | 连续画布 vs 拼接式 | 36 张逐句独立卡片硬切拼接 vs 连续画布（同引擎/同旁白/同字幕语义） | **PASS** |
| C4 | 跨引擎混合 | 同一 spec：HF 前 24.0 s + Pillow 后 27.57 s | **PASS（有缝）** |
| C5 | 360px 盲评（可行部分） | 13 项随机顺序（seed 20261231）静音抽帧审阅 | **PASS** |
| C6 | 带声主观听审 | 客观项（响度/静音/PCM）已记；主观听审无法进行 | **NOT_RUN** |
| C7 | 具名人审 | 无署名审片人 | **NOT_RUN** |
| C8 | 1024 真实授权录屏 | 仍无授权 | **NOT_RUN** |
| C9 | H1 基准身份 | 找不到用户认可的「定时 Codex 成片」 | **NOT_RUN / 缺失证据** |

---

## 1. A：PR #559 CI 修复（head `a9bb013d`，已推送）

### A1 `Repo policy checks`：repo-secrets 失败

- **项目**：`repo-secrets FAILED: 1 unallowlisted match(es)`。
- **方法**：复现 `python scripts/check_repo_secrets.py`，定位到 `research/animation/2026-12-31-round3-final.md:275` 的 `windows_project_path`（交付清单标题里的反斜杠宿主路径）。
- **证据**：改为与同文件第 11 行一致的盘符路径正斜杠写法后，扫描 `1439 tracked text files scanned, 0 violations, 107 allowlisted`；`tests/test_repo_secrets.py` 10 tests OK。
- **结论**：**PASS**。
- **剩余待办**：后续报告统一用正斜杠或占位符，避免再写反斜杠宿主路径。

### A2 `Tests (windows-latest)`：`UnicodeEncodeError: 'charmap' codec`

- **项目**：`test_engine_registry.py` 的子进程 `scripts/engine_render.py` 在 Windows cp1252 控制台输出含中文标签的 JSON 时崩溃（`_emit` 用 `print(..., ensure_ascii=False)`）。
- **方法**：根因修复在 `_emit()` 写输出前 `sys.stdout.reconfigure(encoding="utf-8", errors="replace")`；父进程 `hidden_run` 本就按 UTF-8 解码。不靠设置测试环境变量绕过。
- **证据**：本机 `python tests/test_engine_registry.py` → 17/17 通过；Windows CI 该套件通过（见 A4）。
- **结论**：**PASS**。
- **剩余待办**：未逐一审计其它脚本的 stdout 编码；同类新脚本应沿用 `reconfigure` 或写文件时显式 `encoding="utf-8"`。

### A3 `Tests (ubuntu-latest)`：`EVIDENCE_MISSING`

- **项目**：新增证据回归测试直接读取 `projects/e2e-1024-edit-evidence/sources/source-a-cut.mp4` / `source-b-flow.mp4`；这两个 MP4 是 gitignored 的本机素材，干净 checkout 不存在，导致 Ubuntu runner 报 `EVIDENCE_MISSING … does not resolve to a file`。
- **方法**：新增 `_evidence_1024_media_present()`；`test_frozen_frames_decode_by_exact_frame_number_and_bind_the_receipt` 与 `test_evidence_binding_refuses_swapped_values_frames_and_crops` 在素材缺失时打印 `skip: local comparison clips absent (gitignored media)` 并返回；素材存在时逻辑不变（测量记录 JSON 仍在库内，是 tracked fixture）。
- **证据**：Ubuntu CI 该套件通过（A4）；本机带素材仍跑完两个测试（17/17）。
- **结论**：**PASS**。
- **剩余待办**：CI 不再覆盖这两条「精确帧解码/证据拒绝」回归；若要在 CI 覆盖，需要库内可生成的小夹具或随机生成的合成素材夹具（待另行设计）。

### A4 推送后 CI

- **证据**：`gh pr checks 559`（head `a9bb013d`）：`Repo policy checks` pass 16s；`Tests (ubuntu-latest)` pass 2m12s；`Tests (windows-latest)` pass 4m16s。本轮报告与交付提交后的同一次 PR 复跑以 PR #559 最新检查为准。
- **结论**：**PASS**。

---

## 2. 调研先行（引擎测试前完成）

调研笔记：`.scratch/spikes/round4/research/engine-research-notes.md`（400 行；交付副本 `550-round4-research-notes.md`）。标注口径：`[厂]`=官方仓库/版本文档/官方 CLI 文本；`[社]`=社区/创作者公开经验；`[测]`=本仓已有文件/回执引用或本轮只读核对。

| 引擎 | 官方版本核对 | 与本机/本仓对照 | 与测试结论的关系 |
|---|---|---|---|
| Huashu Art Motion | 本机 skill 1.2.0；上游最新 **1.3.2**（2026-12-11）；v1.3.1 修复空 favicon 导致 Chrome 404 退出；MIT；单参数化片段 ≤8 s、交付门禁为官方设计 `[厂]` | 共享 skill store 1.2.0；`scripts/huashu_render.py` 是 favicon 204 包装；旧六模板主题 `ink #202B31` 在 `bg #0F1117` 上对比度 1.30:1，DNA 色 `#F1F5F9` 为 17.22:1 `[测]` | 1.2.0 可用但需 DNA 调色板；见 B1 |
| Manim Community | 锁 0.22.1 是**正式稳定版**（2026-10-27）；当前最新稳定仍 0.22.1；预发布 0.30.0a1；Python ≥3.11、Cairo/Pango、LaTeX 仅 MathTex/Tex 需要；`manim render -ql` 等 `[厂]` | 锁路径 `2026-11-17/_tmp/manim-venv` 不存在；系统 Python 无 `manim`；允许目录内无可用 venv；`2026-12-30` 八引擎验收有输出但未记录解释器 `[测]` | NOT_RUN；见 B2 |
| Easel | v0.3.0（2026-10-12，commit `bb3c8ff…`，Apache-2.0）；官方定位是内容工作台/Agent，不是渲染器；tag 曾被原地替换，身份用 commit + tree digest `[厂]` | 本 worktree 无 `.runtime/easel-v030`；另一 worktree 有干净的 v0.3.0 git clone（HEAD=`bb3c8ff…`，1073 文件与 pin `blob_count` 一致），可用作只读运行时 `[测]` | 见 B3 |
| HyperFrames | 基线 0.8.222 批准于 2026-10-31（离线 media-use 资产操作）；本机实渲 0.10.75（Node ≥22.19）；0.10.x 有 Node 下限与 SDK 变化；`hyperframes init --help` 仍写 `hyperframes.json` `[厂]` | 导入契约 `hyperframes_import.py::VERSION="0.8.222"` 且要求 baseline=0.8.222、composition 必须含 `index.html`+`hyperframes.json`+`package-lock.json`；shot-spec 适配器输出只有 `index.html`+`gsap.min.js`+`font.ttf` `[测]` | 见 B4 |
| Motion Canvas | 稳定 3.17.2（2024-12-14），预发布 3.18.0-alpha.0；无官方 headless CLI（issue #415 仍 open，PR #1055 仍 draft）；官方导出仅编辑器 `[厂]` | 扩展目录无 `node_modules`；probe `EDITOR_EXPORT_REQUIRED` `[测]` | 结论保持；见 B5 |
| Huashu Motion | 上游最新 **0.6.1**（2026-11-23）；本机 0.3.1（commit `52467f9…`，与锁一致）；0.4.0 起有 `vendor/om.js` 破坏性变化；`om` CLI 为 HTML+GSAP 单文件片 `[厂]` | 工具链目录存在 0.3.1；`huashu_motion_backend.resolve_runtime` 只认 env 或仓库 `.runtime`，不自动查工具链；probe 固定 `available=false`（手动 film 授权）`[测]` | 结论保持；见 B6 |

主要来源（访问 2026-12-31）：`https://github.com/alchaincyf/huashu-art-motion`（releases/Releases v1.3.2）、`https://github.com/alchaincyf/huashu-art-motion/releases`、`https://www.huasheng.ai/skills/huashu-art-motion/`、`http://www.zhooke.com/blog/ai-tools/huashu-art-motion.html`（`[社]`，仅实测安装，未跑整片）、`https://github.com/ManimCommunity/manim/releases/tag/v0.22.1`、`https://docs.manim.community/en/stable/installation.html`、`https://docs.manim.community/en/stable/guides/configuration.html`、`https://github.com/ZJU-REAL/Easel/releases/tag/v0.3.0`、`https://github.com/motion-canvas/motion-canvas`、`https://github.com/alchaincyf/huashu-motion`、`https://github.com/heygen-com/hyperframes`。

---

## 3. B：未实渲引擎与兼容性（逐项）

### B1 Huashu Art Motion 1.2.0（实渲 + 评测）

- **项目**：本机 probe `available=true, version=1.2.0`；测试是否能作为当前内容的候选渲染器。
- **方法**：先调研（§2）；使用项目 `scripts/huashu_render.py`（官方 `scripts/engine/render.py` 的 favicon-404 包装）渲染两个**同题材**参数化片段：
  1. `fifo-queue-whiteboard`（grammar `y3_whiteboard`，7.0 s / 210 帧）：等待区 → 处理位 → 02 到达 → 01 用时 4 秒 → 02 接手；
  2. `fifo-wait-bars`（grammar `t3_finance_chart`，6.0 s / 180 帧）：实验 A=3.0 s、实验 B=5.0 s，高亮「多等 2 秒」。
  两片段均 1080×1920 / 30 fps、静音、DNA 调色板（bg `#0F1117`、ink `#F1F5F9`、accent `#38BDF8`、surface `#161B26`）；另各渲染一份旧主题（ink `#202B31`）作对比度对照。运行 `metrics.py`（5 fps / 90×160 灰度 MAD）与无账号 `video_eval`（时长/音轨硬项不适用于单段剪辑），并抽取 360px 帧目检。
- **证据**：
  - 实渲成功，单段约 11–14 s（两次重跑含浏览器启停）；输出 SHA-256 前 16：白板 `6f3187cff19bbf03`、柱图 `392d07bcdd3d8e8c`。
  - 规格：1080×1920、30/1 fps、h264/yuv420p、**无音轨**、`ffprobe` 颜色字段 `[null,null,null,null]`（BT.709 VUI 三元组不完整；`video_eval` 记为 `BT709_METADATA_INCOMPLETE` 而非 FAIL）。
  - 活动度（5 fps）：白板 28/34 活跃（0.824）、平均 MAD 1.387、最长近静止 0.4 s；柱图 10/29 活跃（0.345）、平均 MAD 0.979、**最长近静止 3.6 s（起点 1.6 s）**。旧主题：白板 0.382 / 1.2 s / 0.475，柱图 0.276 / 3.8 s / 0.560（深色字在深底上几乎不可见，像素变化更小）。
  - 360px 目检：`fifo-wait-bars`（DNA 调色板）标题/柱顶数值/轴标签可读，柱图干净；下方约 25–30% 区域为留白；第一帧动画期只显示第一根柱（entry）。`fifo-queue-whiteboard` 内容集中在**右侧一列**（图标+标签逐个画出），左侧与下方约 60% 空白；绘制中的画笔/图形在部分帧贴近右边；文字可读但与账号连续画布相比信息密度低、像单镜工具片段。旧主题下标题/标签几乎无法辨认（与 1.30:1 对比度一致）。
  - 限制：官方单个参数化片段 ≤8 s；本引擎是 clip-grammar 契约，不消费 shot spec；未跑 36 句整片、未跑 adapter 项目级 preflight/登记流。
- **结论**：**PARTIAL**（能出静音片段，DNA 调色板下可读；但柱图 3.6 s 近静止超过 FI DNA 上限 2.0 s，白板右纵列留白大，缺 BT.709 标签；旧主题不可直接用）。
- **剩余待办**：如要作为正式候选，需要按官方镜头表 → `storyboard_lint` → 逐镜 → `qa.py` → `deliver.py` 走完整片（必须多镜拼接）；适配器端到端项目流；是否升级到 1.3.x 需另行批准；补音轨/字幕路径。

### B2 Manim 0.22.1

- **项目**：本机是否有可用 Manim venv/解释器；有则同 spec 非 MathTex 镜头测试。
- **方法**：先调研（§2）；`engine_registry.probe("manim")`；`python scripts/manim_render.py projects/e2e-p3-manim --preflight --json`；检查 `runtime/manim.lock.json` 的 `venv_path`；在系统 Python 与允许目录（工具链目录、worktree 目录、输出目录、软件目录四处的浅层检索）查找 `manim` 模块/`manim.exe`/`manim-*.dist-info`/`pyvenv.cfg`。
- **证据**：probe `available=false, version=null`，note `set CONTENTOPS_MANIM_PYTHON to the isolated Manim venv interpreter`；preflight 返回 `BLOCKED / MANIM_VENV_MISSING: …/2026-11-17/_tmp/manim-venv/Scripts/python.exe`；该 venv 目录不存在；当前 Python 3.13 `import manim` → `ModuleNotFoundError`；允许目录内未发现 Manim 安装；`2026-12-30/550-eight-engine-eval/manim/` 有两个 6 s 场景 MP4 与 360px 联系表，但回执未记录当时使用的解释器路径，本机也找不到可执行它。
- **结论**：**NOT_RUN**（缺 CUDA-free Python 解释器不影响，但缺隔离 venv 与 `manim` 包；安装新运行时按政策需用户授权）。
- **剩余待办**：获授权后建隔离 venv（`python -m venv <dir> && <dir>/Scripts/python -m pip install manim==0.22.1`），设 `CONTENTOPS_MANIM_PYTHON`，用同一 shot spec 的非 MathTex 镜头补测；不要使用 MathTex/LaTeX（本仓记录在 Windows 提权下会挂起）。

### B3 Easel v0.3.0（作为合成器对照）

- **项目**：本 worktree 无 `.runtime/easel-v030`；检查其它 worktree 是否有冻结运行时，有则作为合成器做对照。
- **方法**：先调研（§2）；只读核对 `<OTHER_WORKTREE>/.runtime/easel-v030`：`resolve_easel(root=<OTHER_WORKTREE>, live=False)` → `OK`（`git_head`, commit `bb3c8ff…`, tag v0.3.0, 1073 文件与 pin `blob_count` 一致；未重算 `tree_sha256`）。在 Round 4 临时进程内把 resolver 指向该外部树（不改仓库代码、不复制运行时、不写对方目录），调用 `scripts/assemble_easel._run_impl`（`candidate_dir` 指向 scratch）对 Round 3 的 FI 纯画面 `fi-pillow.mp4`（1547 帧 / 51.566 s）与旁白 `voice.wav` 做一次真实合成（单镜 storyboard，字幕已在纯画面内烘焙，故未走字幕烧录分支）；与 `engine_render.py --compose`（FFmpeg 8.1.1）输出逐项对比。
- **证据**：
  - `_run_impl` → `status: OK`；upstream `assemble.py` 返回码 0，promotion 成功；输出 `easel.mp4` SHA-256 前 16 `54b4b6964426c878`；1547 帧 / 51.567 s / 1080×1920 / 30 fps / h264 yuv420p / **BT.709 三元组 + tv**。
  - 与 FFmpeg 合成对比：视频帧在 2/10/25/40/50 s 的灰度帧 MAD 0.026–0.033（基本只是二次编码差异）；`video_eval` 两者均 `PARTIAL`，唯一非 PASS 项都是 `loudness_advisory`；FI 硬检全部 PASS。
  - 音频差异：Easel 输出 AAC 48 kHz **双声道**，`ffmpeg` 合成输出 **单声道**；PCM 哈希不同（Easel `229ad136…` vs FFmpeg `88f5b33a…`）；两者整合响度均 −21.1 LUFS，但真峰 Easel −4.9 dBTP vs FFmpeg −1.9 dBTP（Easel 输出电平/声道处理不同）。
- **结论**：**PARTIAL**（真实合成对照成功 → 合成器路径可用；但运行时来自外部 worktree，本 worktree 仍无 `.runtime/easel-v030`；pin 的 `tree_sha256` 未独立复算；仅测单镜+无字幕烧录；输出音频为双声道而非当前标准的单声道；ADR-023 仍未拍板）。
- **剩余待办**：如选 Easel 作生产合成器，需按 ADR-023 具名批准并在本仓规范位置安装/校验运行时（或由裁决固定外部运行时身份并复算 digest）；补烧录字幕与多镜 storyboard 对照；明确音频声道/真峰标准。

### B4 HyperFrames 生产导入锁 0.8.222 与实渲 0.10.75

- **项目**：验证 `src/contentops/media/hyperframes_import.py`（锁 0.8.222）与实渲 0.10.75 的兼容性。
- **方法**：先调研（§2）；读取 `hyperframes_import.py` 契约；用 `tests/test_hyperframes_import.py` 的测试夹具生成器在临时目录做 4 个真实 `validate()` 调用（①0.8.222 基线；②spec 声明 0.10.75；③spec/baseline 都改 0.10.75；④composition 缺 `hyperframes.json`/`package-lock.json`）；用 `engine_render.py --hyperframes` 在 0.10.75 实渲的 Round 3 纯画面检查契约的技术形态；列出 shot-spec 适配器生成的 composition 文件清单。
- **证据**：
  - `hyperframes_import.VERSION = "0.8.222"`，`runtime/media-use-runtime-baseline.json.version = "0.8.222"`；本机 `node hyperframes.mjs --version` = `0.10.75`。
  - ①`baseline_0.8.222_fixture` → OK（dict receipt）。
  - ②`declared_0.10.75` → `ValueError: HYPERFRAMES_SCHEMA_OR_VERSION`（spec 的 `runtime_version` 必须等于硬编码 0.8.222）。
  - ③`baseline_updated_0.10.75` → `ValueError: HYPERFRAMES_PIN_CHANGED`（baseline 必须等于 0.8.222）。
  - ④去掉 `hyperframes.json`/`package-lock.json` → `ValueError: HYPERFRAMES_COMPOSITION_PROVENANCE_REQUIRED`。
  - 0.10.75 实渲产物 `fi-hyperframes.mp4` / `1024-hyperframes.mp4` 技术形态满足导入契约的媒体要求（1080×1920、30/1、h264 yuv420p、无音轨、全解码通过；SHA 前 16 `0a61ce7bd73875f1` / `a1de31e01fe496be`）。
  - shot-spec 适配器 composition 目录文件：`font.ttf`、`gsap.min.js`、`index.html`（半透明渲染过程另有 `.hyperframes/`）；缺导入契约要求的 `hyperframes.json` 与 `package-lock.json`。
  - 0.10.75 CLI 的 `init --help` 仍提及将元数据写入 `hyperframes.json`（格式概念仍存在）；导入适配器是 `IMPORT_EXISTING` 静态导入，不调用运行时 CLI。
- **结论**：**FAIL（当前 0.8.222 导入契约不接受 0.10.75 产物）**；但 shot-spec 渲染主链（`engine_render.py --engine hyperframes`，Round 3 已在 0.10.75 上实渲）不走这条导入契约，因此**不受此阻断**。兼容性缺口是版本硬锁 + provenance 文件清单，不是已发现的运行时 API 破坏。
- **剩余待办**：若要恢复生产导入路径，需授权把 `VERSION`、`media-use-runtime-baseline.json`、包锁、机器测试与批准记录一起对齐（并重跑导入测试）；或者由 ADR 明确「导入契约只服务离线 media-use 0.8.222，shot-spec 渲染路径不受其管」。本轮未修改任何锁或批准状态。

### B5 Motion Canvas 3.17.2

- **项目**：复核结论。
- **方法**：调研官方版本/导出方式（§2）；`engine_registry.probe` 默认与设置 `CONTENTOPS_MOTION_CANVAS_ROOT=extensions/motion-canvas` 各一次。
- **证据**：默认 `available=false, version=null`；带 root `available=false, version=3.17.2, export_mode=EDITOR_EXPORT_REQUIRED`；扩展目录无 `node_modules`；上游稳定仍 3.17.2（2024-12-14），issue #415 headless 仍 open、PR #1055 仍 draft；社区 `?render` 浏览器方案非官方接口。
- **结论**：**NOT_RUN（维持「建议退役」）**。
- **剩余待办**：等官方 headless CLI/合并的导出接口后再复议；当前不能满足无人值守复跑链。

### B6 Huashu Motion 0.3.1

- **项目**：复核结论。
- **方法**：调研（§2）；`engine_registry.probe` 默认与 `CONTENTOPS_HUASHU_MOTION_ROOT=<TOOLCHAINS>/huashu-motion/0.3.1`；只读查看 `<TOOLCHAINS>/huashu-motion/0.3.1/package.json` 与 `scripts/huashu_motion_backend.py` 的 `resolve_runtime`/授权逻辑。
- **证据**：默认 `available=false`（note：manual film authorisation）；带 root `version=0.3.1` 仍 `available=false`；工具链包版本 0.3.1（与 `runtime/huashu-motion.lock.json` 的 commit `52467f9…` 一致）；后端只接受 `CONTENTOPS_HUASHU_MOTION_RUNTIME`/`HUASHU_MOTION_RUNTIME` 或仓库 `.runtime/huashu-motion`，且要求项目内已人工撰写 `motion/huashu-motion/`（`index.html` + `vendor/gsap.min.js`）。
- **结论**：**NOT_RUN（维持「暂停待补测」）**。
- **剩余待办**：若复测，需先手写一个项目内 film 并完成手动 film 授权；上游 0.6.1 与 0.3.1 有 breaking change，升级不在本轮范围。

---

## 4. C：消融、对照与 360px 盲评（逐项）

### 公共控制变量（C1–C4）

- 同一 FI 内容/旁白：Round 3 的 `voice.wav`（SHA-256 前 16 `0b6ae8bdcbe0e628`）；同一 1080×1920 / 30 fps；同一 `caption_events` 文本与毫秒；同一调色板/字体规格；同一 `pillow-ffmpeg` 引擎（Pillow 12.3.0 + FFmpeg 8.1.1）；同一 `engine_render.py --compose` 合成；四条消融成片与 Round 3 FI 控制片 PCM 同哈希 `88f5b33a5fb313e1`、均为 1547 帧 / 51.567 s；音频 −21.1 LUFS / −1.9 dBTP。
- 控制片：Round 3 `fi-pillow-audio.mp4`（`scope: control-r3-pillow`），SHA-256 前 16 `ff93bb445cefe615`；spec `.scratch/spikes/round3/fi/shot-spec-fi-film.json`；纯画面 `fi-pillow.mp4` SHA 前 16 `369e32e6831e1250`。
- 全部成片、spec、回执、联系表在交付目录 `550-round4/`；评测原始 JSON `550-round4-ablation-eval.json`。

### C1 同引擎版式消融

- **项目**：同一引擎（`pillow-ffmpeg`）换版式（把 stage 与读数面板上下对调：stage `[7,47,86,20]`、panel `[7,24,86,18]`，其余事件/时间/字幕/字体/旁白不变）。
- **方法**：从控制 spec 派生 `fi-spec-layout.json`，实渲 1547 帧后合成同一 `voice.wav`；5 fps MAD 活动度 + `video_eval` + 360px 盲评板（board-10）。
- **证据**：1547 帧 / 51.567 s；PCM `88f5b33a…`（与控制一致）；活跃帧 77/257 = **0.300**（控制 79/257=0.307）；最长近静止 **1.2 s**（起点 14.4 s；控制 1.0 s@0.0）；平均 MAD 0.318（控制 0.348）；`video_eval` **PARTIAL**（`active_frame_ratio` 恰好 30.0%，由 rubric 判 PARTIAL；`static_hold_limit` PASS；`loudness_advisory` PARTIAL）。360px：面板在 stage 上方，文字无截断重叠，可读性与控制相近。
- **结论**：**PASS（消融成立：改版式不改变节拍挡位，最长静止仍远低于 FI 2.0 s）**。
- **剩余待办**：只试了一种版式变体；未覆盖 HF/Remotion 的版式对照。

### C2 同引擎节拍消融

- **项目**：同一引擎、同版式，去掉 Round 3 新增的 36 条每句状态线与模型时钟（`clock` 对象 + `ticks` 刻度；保留到达/交接/复算等核心事件文本、01/02 对象位移、进度条事件、柱状条及全部字幕/旁白）。
- **方法**：派生 `fi-spec-rhythm.json`，实渲并合成；同口径指标 + board-01。
- **证据**：1547 帧 / 51.567 s；PCM `88f5b33a…` 相同；活跃帧 35/257 = **0.136**（控制 0.307）；最长近静止 **5.8 s**（起点 0.0；控制 1.0 s）；平均 MAD 0.219；`video_eval` **FAIL**：`static_hold_limit` FAIL（5.8 > 2.0）+ `active_frame_ratio` PARTIAL + `loudness_advisory` PARTIAL。360px（board-01）：无时钟/刻度，状态线只在少数事件出现，画面长时间停在同一状态。
- **结论**：**PASS（因果成立：Round 3 的 `static_hold_limit` 由 FAIL 转 PASS 来自「每句状态线 + 模型时钟」的节拍设计，不是引擎或版式差异）**。
- **剩余待办**：未把「状态线」与「时钟」拆成两个独立因子；未跨账号（1024）重复。

### C3 连续画布 vs 拼接式（正式对照）

- **项目**：同一引擎、同一旁白、同一字幕语义、同一画幅/调色板；拼接式 = 36 张逐句独立卡片（每句一张卡，标题=该句状态线，保留同一读数面板/`replay_fifo.py`/结论行/字幕，不含持续 stage 对象与时钟），每张卡片按旁白时间精确切帧独立渲染，再以硬切拼接成 1547 帧；连续画布 = Round 3 FI 连续 spec 控制片。
- **方法**：脚本 `build_specs.py` 生成 `card-00..35.json`（帧边界按 `timeline.json` 取整并核对总帧 1547）；`render_ablation.py` 用 `pillow-ffmpeg` 逐卡实渲（36 段，合计 1547 帧）；`ffmpeg concat -c copy` 硬切拼接；`engine_render --compose` 加同一 `voice.wav`；对比指标与 360px（board-04）。
- **证据**：1547 帧 / 51.567 s；PCM `88f5b33a…`；活跃帧 35/257 = **0.136**，恰好等于 35 个拼接边界（卡片内部无运动；每卡时长 0.6–1.9 s，故最长近静止仅 1.6 s@49.8，`static_hold_limit` PASS）；`big_changes` 0（每句换字变化未达 MAD 10）；平均 MAD 0.258；`video_eval` **PARTIAL**（`active_frame_ratio` PARTIAL）。360px（board-04）：标题/面板/字幕均无截断重叠，但每句重置版面、标题长句换行、面板与标题之间大片空白、无持续对象；观感是「每句一张卡」的翻页式。连续控制：活跃 0.307、最长静止 1.0 s、0 次大跳切，同一对象与时钟跨句延续（board-12/board-08 等）。
- **结论**：**PASS（正式对照完成：本题材下连续画布的持续状态与活跃度显著优于逐句硬切拼接；拼接式仅因卡片≤2 s 规避了静止阈值，指标不能单独证明观感）**；H4 在本题材得到支持。
- **剩余待办**：未复现旧版 v4.2/v5 的 5 镜拼接模板（本轮用同内容的 36 张逐句卡片作受控对照）；未做带声整片盲评与具名评审；未做 1024 题材的拼接对照。

### C4 跨引擎混合（两个引擎拼同一 spec）

- **项目**：同一 spec 的跨引擎混合：前 720 帧（0–24.0 s，第 18 句前）来自 Round 3 `hyperframes 0.10.75` 纯画面，后 827 帧来自 `pillow-ffmpeg` 纯画面；重编码同编码参数后 concat，合成同一 `voice.wav`。
- **方法**：`select=lt(n,720)` / `select=gte(n,720)` 帧级切片，`-c:v libx264 -pix_fmt yuv420p -color_* bt709`，concat 滤镜合并，`engine_render --compose` 加旁白；测总帧、活动度、`video_eval`、切换边界帧 MAD。
- **证据**：1547 帧 / 51.567 s；PCM `88f5b33a…`；活动度 103/257 = **0.401**；最长近静止 1.0 s@0.0；平均 MAD 0.417；`video_eval` **PARTIAL**（仅 `loudness_advisory`）。边界帧：HF 内部 719→720 MAD 0.004、Pillow 内部 0.002，**混合片 719→720 MAD 7.145**（跨渲染器字体/抗锯齿差异造成的可见接缝，但 <10 大跳切阈值）；混合片第 720 帧与 Pillow 第 720 帧 MAD 0.079。360px（board-02）：内容连续、无缺帧，上下排有轻微字体/亮度差（前 4 格 HF、后 4 格 Pillow）。
- **结论**：**PASS（一两个镜头的跨引擎混合可行；但 24.0 s 处有可见渲染器接缝，不是无缝混合）**。
- **剩余待办**：若要生产使用，需要跨引擎字号/字重/颜色校准或把接缝设计到叙事切点；未测 1024 片段混合。

### C5 360px 随机顺序静音盲评（可行部分）

- **项目**：随机顺序、静音、360px 抽帧审阅。
- **方法**：13 个条目（Round 3 六条最终片；Round 4 layout/rhythm/stitched/hybrid；Easel 合成片；Huashu 两条片段）用 `random.seed(20261231)` 打乱顺序，按 8 个等距时间点各抽一张 360px 宽帧排成 4×2 板，文件名 `board-01..13` 不含身份；先看板记录观感，再看 `blind-mapping.json` 解盲。审阅由 Claude 的视觉检查完成（非具名人类审片；未做连续播放和带声）。
- **证据（解盲后逐板记录）**：

| 板 | 条目 | 观察（360px 静音抽帧） |
|---|---|---|
| 01 | ablation-rhythm | 同连续画布版式但无时钟/刻度，仅少数事件状态线；可读，长时间同一状态 |
| 02 | hybrid-hf-pillow | 内容连续、无缺帧；上半排（HF）与下半排（Pillow）有轻微字重/亮度差 |
| 03 | round3-fi-remotion | 连续画布完整；刻度数字/面板小字偏小偏灰；无截断重叠 |
| 04 | stitched-cards | 每句一张卡：标题换行、纵向留白大、无 stage/时钟；字幕/面板可读 |
| 05 | round3-1024-hyperframes | 1024 双窗；窗内源画面小字最吃力；读数表密但主要数值可见；字幕清楚 |
| 06 | round3-1024-remotion | 1024 双窗；同样密；灰字对比度偏低但无截断/重叠 |
| 07 | round3-fi-hyperframes | 连续画布；标题与主体可读；刻度/命令/灰色小字对比度偏低 |
| 08 | easel-compose | 连续画布；与 Pillow 版视觉一致；小字偏小，无截断重叠 |
| 09 | round3-1024-pillow | 1024 双窗；部分帧窗内只显示局部取景；读数表与字幕完整可读 |
| 10 | ablation-layout | 面板在 stage 上方；阅读顺序变化但可读性相近，无截断重叠 |
| 11 | huashu-whiteboard | 图标+标签在右侧纵列逐个绘制；左/下大片空白；文字可读，画笔/图形贴右缘 |
| 12 | round3-fi-pillow | 连续画布控制；主要文字可读；刻度数字/面板小字偏小偏灰 |
| 13 | huashu-bars | 柱状图干净可读；首帧为入场期只出现第一根柱；下方约 25% 留白 |

  共性：三款 1024 引擎在 360px 静音抽帧下基本无法区分；FI 系列的主标题/读数/字幕在 360px 可读，**刻度数字、面板小字、`python replay_fifo.py` 与源窗内小字是共同的低对比/小字号问题**；未发现主要元素被裁切或重叠。
- **结论**：**PASS（可行部分完成：随机顺序静音抽帧审阅已做并记录；含 AI 视觉检查，不等于具名人类盲评）**。
- **剩余待办**：具名人类在 360px 连续播放下的静音/带声盲评；真机抖音 UI 安全区实测。

### C6 带声主观听审与客观项

- **项目**：带声评价。
- **方法**：本会话无听觉输入能力 → 主观听审不可能；只做程序化客观项。
- **证据**：FI 控制与四条消融成片 PCM 同为 `88f5b33a5fb313e1…`（旁白为同一 `voice.wav`）；响度 −21.1 LUFS / 真峰 −1.9 dBTP（FFmpeg compose）；Easel 合成 −21.1 LUFS / −4.9 dBTP，双声道；`video_eval` 的 `audio_loudness` 全 PASS，`loudness_advisory` PARTIAL（−21 LUFS 接近建议线）；音频全长与画面同长。
- **结论**：**NOT_RUN（主观听审）；客观项已核对**。
- **剩余待办**：找具名听审人做静音/带声、随机顺序盲审（可复用交付里的 board 以外再生成带声序列）。

### C7 具名人审

- **项目**：具名 human review。
- **方法/证据**：本轮无具名审片人签名；所有回执仍 `human_review: NOT_RUN / PENDING`、`production_ready: false`、`publish_authorized: false`。
- **结论**：**NOT_RUN**。
- **剩余待办**：由用户/具名审核人完成并写回执。

### C8 1024 真实授权录屏

- **项目**：1024 账号真实操作录屏。
- **方法/证据**：仍无用户授权的真实录屏；Round 3 的 1024 成片继续使用项目自有诊断动画并在画面/字幕标注「自制对照，不是线上录屏」，`real_source_ratio` 为 0%（DNA 要求 ≥70%）；`capture-plan` / `claims.json` / `qc_video` 正式项目回执未做。
- **结论**：**NOT_RUN**。
- **剩余待办**：用户授权录屏范围后走 `capture-plan → assets → claims → qc_video` 正式链替换。

### C9 H1 基准片身份

- **项目**：用户认可的「定时 Codex 成片」身份。
- **方法**：沿用 Round 1 搜索结论；本轮只做一次有界文件名检索（`<OUTPUT_ROOT>/X-SuperPlay-ContentOps` 深度≤4 的 `*codex*`），未见候选成片（仅一个 2026-11-25 的临时目录）。
- **证据**：没有用户具名的文件/SHA/出处；v4.2（`d30ff809…`）与 v5（`d67be034…`）继续只作临时对照、非基准。
- **结论**：**NOT_RUN / 缺失证据**。
- **剩余待办**：用户指认基准文件、SHA 或出处。

---

## 5. 交付清单（`<OUTPUT_ROOT>/X-SuperPlay-ContentOps/2026-12-31/550-round4/`）

- 消融/对照成片（均 1080×1920 / 30 fps / 1547 帧 / 51.567 s / H.264 yuv420p / AAC 48 kHz 单声道，`video_eval` 结果见 `550-round4-ablation-eval.json`）：`fi-layout-audio.mp4`、`fi-rhythm-audio.mp4`、`fi-stitched-audio.mp4`、`fi-hybrid-audio.mp4`；纯画面 `fi-layout.mp4`、`fi-rhythm.mp4`、`fi-stitched.mp4`、`fi-hybrid.mp4`；合成回执 `*.receipt.json`；联系表 `*-contact.jpg`；spec `specs/`（layout、rhythm、36 张 card、`specs-manifest.json`）。
- Huashu Art Motion：`huashu/fifo-queue-whiteboard.mp4` / `.json`、`huashu/fifo-wait-bars.mp4` / `.json`、旧主题对照 `*-oldtheme.*`、360px 静帧、`metrics.json`、`video_eval.json`。
- Easel 合成：`easel/easel-compose.mp4`、`550-round4-easel-result.json`、`550-round4-easel-eval.json`。
- 360px 盲评：`blind/board-01..13.jpg`、`blind/blind-mapping.json`（含 seed 与每板时间点）。
- 证据：`550-round4-manifest.json`（全部文件 SHA-256/字节）、`550-round4-ablation-eval.json`、`550-round4-probe.json`、`550-round4-hfcompat.json`、`550-round4-research-notes.md`、本报告副本。

## 6. 复跑命令索引（从仓库根目录；环境变量见 Round 3 §4.5）

```bash
# 修复验证
python tests/test_engine_registry.py
python tests/test_repo_secrets.py
python scripts/check_repo_secrets.py

# Easel 合成对照（需把外部 v0.3.0 运行时树的只读路径在执行脚本里指向 <OTHER_WORKTREE>）
python .scratch/spikes/round4/easel/compose_with_easel.py

# 消融 spec / 渲染 / 拼接混合 / 评测
python .scratch/spikes/round4/ablation/build_specs.py
python .scratch/spikes/round4/ablation/render_ablation.py
python .scratch/spikes/round4/ablation/finish_ablation.py

# Huashu Art Motion 片段（PYTHONUTF8=1）
python scripts/huashu_render.py --spec .scratch/spikes/round4/huashu/fifo-queue-whiteboard.json --out .scratch/spikes/round4/huashu/fifo-queue-whiteboard.mp4
python scripts/huashu_render.py --spec .scratch/spikes/round4/huashu/fifo-wait-bars.json --out .scratch/spikes/round4/huashu/fifo-wait-bars.mp4

# HyperFrames 契约兼容
python .scratch/spikes/round4/hfcompat/hfcompat_check.py

# 360px 盲评板与交付
python .scratch/spikes/round4/make_blind.py
python .scratch/spikes/round4/deliver_round4.py
```

## 7. NOT_RUN 与剩余待办汇总

- **仍 NOT_RUN**：Manim 实渲（缺隔离 venv）；Motion Canvas 实渲（无 headless 导出）；Huashu Motion 实渲（需手动 film 授权）；具名人审与带声主观盲评（含连续播放）；1024 真实授权录屏与正式 `claims/qc_video` 链；H1 基准片身份；生产真机安全区/封面/发布。
- **已有限定结论但仍需补**：Huashu Art Motion（片段可用、整片与适配器项目流未测）；Easel v0.3.0（单镜+无字幕合成成功；规范运行时安装、字幕烧录、多镜未测；ADR-023 待拍板）；HyperFrames 0.8.222 导入契约（FAIL；升级锁或改契约需授权与 ADR）。
- **本轮未做**：不合并 main、不自动批准 human review、不发布、未调用付费 provider、未改 `.runtime/easel/` 与 `Easel/`、未修改外部 worktree、未提交本机私有文件或绝对宿主路径、未修改任何 rubric/阈值/版本锁。
