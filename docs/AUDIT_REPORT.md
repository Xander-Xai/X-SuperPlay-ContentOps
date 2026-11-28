# X-SuperPlay-ContentOps 仓库与本地运行环境全量只读审计报告

> 审计基准提交：`3b2fec9`（`feat(video): B-roll-first workflow with cloned voice and reviewed canvas`）  
> 工作区状态：存在 **66** 项未提交/未跟踪改动（`git status --porcelain` 计数），处于“Phase 1/2 收敛重构半途”状态  
> 审计性质：**严格只读审计**（未修改任何业务代码、测试、配置或环境文件）  
> 历史对照文档：[`docs/AUDIT-REPORT.md`](AUDIT-REPORT.md)（2026-10-03 历史审计）

---

## 审计结论摘要

1. **架构处于“双轨分裂（Split-Brain）”半收敛态**：工作区通过未提交改动新增了 Audio-First + HyperFrames 视频引擎（`scripts/render_hyperframes.py`、`scripts/lint_copy.py`、`templates/video/`）以及 JSON 确定性图文卡渲染引擎（`scripts/render_cards.py --cards-json`、`templates/carousel/`），但在主生产编排器 `scripts/m5_production.py` 中，**`stage_motion` 仍拒绝 `hyperframes` 后端，`stage_compose` 仍硬编码调用 `assemble_easel.run()`，`stage_visual_qc` 仍强依赖已归档的 Huashu `film_gate.py`**。结果是统一入口 `scripts/make_content.py` 放行 `hyperframes` 门禁后，进入 `produce_video.py` → `m5_production.py` 会直接阻断。
2. **DIA（Nari Labs Dia TTS）完整性结论：零组件安装与接入（0 / 6 层存在）**。仓库代码、配置、依赖、CLI、MCP、宿主 Skills 及环境变量中均不存在 DIA 相关实现或配置，无法进行任何局部或端到端调用。
3. **长期使用本地 Windows SAPI / Edge TTS 的根因并非单一错误，而是 4 层叠加**：(a) `scripts/run_v1.py` `fallback` 模式存在 `Windows SAPI -> espeak -> 静音 WAV` 的静默吞异常回退，`easel` 模式默认 `edge-tts`；(b) 已提交 `HEAD` 中账号 DNA 缺失真实 `voice_id` 且误用存在认证/Host/多行截断/无字级时间戳缺陷的 `mmx-cli` 1.0.27；(c) 历史 9 个测试项目全部落盘为 `windows_sapi`（`Microsoft Huihui Desktop (zh-CN)`）；(d) 当前虽已证实 `MINIMAX_API_KEY` 与 2 个克隆音色在宿主侧可用，但 `.env` 缺少对应订阅 Key 且未提交改造尚未接通下游渲染主链路。
4. **动效与图文存在显著“指令漂移”**：账号配置 `render.engine` 仍为 `"easel"`、账号 Prompt 仍要求输出 `easel.yaml` 且画面配比（65/30/5）与账号 JSON（70/25/5）冲突；`x-superplay-design-direction` / `x-superplay-broll-production` 等 Skill 仍指令由 Remotion/Manim 主导而非 HyperFrames；新模板 `tech-demo-pip/index.html` 本身违反 HyperFrames 禁用 `filter: blur(...)` 与 `box-shadow`/`radialGradient` 规范。
5. **音画同步与图文能力存在明确缺口**：新引擎 `render_hyperframes.py` 已实现 Beat 起点对齐 MiniMax 字级时间戳，但 PiP 持续时长仍硬编码（`3200ms`/`3400ms`）、默认截图硬编码到 `projects/easel-review/...`；图文卡 `render_cards.py --cards-json` 与 `render_cards.mjs` 存在本机 `D:/Toolchains/npm-global/...` 与 `C:/Windows/Fonts` 硬编码、仅 2 套皮肤且未接入 `make_content.py` 主自动化流。

---

## 一、本地运行环境与仓库实测基线

### 1.1 运行环境探针（`scripts/doctor.py --json`）

实测输出摘要如下（退出码 `0`，`"ok": true`）：

| 检查项 | 状态 | 实测值 / 路径 | 说明 |
|---|---|---|---|
| `python` | PASS | `3.13.14`（`.venv\Scripts\python.exe`） | 满足 `>=3.10` |
| `node` | PASS | `24.16.0`（`C:\Program Files\nodejs\node.EXE`） | 满足 `>=22.19` |
| `ffmpeg` / `ffprobe` | PASS | `8.1.1-essentials_build` | 可用 |
| `hyperframes` | PASS | `0.9.104`（via `npx.CMD`） | CLI 可解析 |
| `git` | PASS | `2.50.1.windows.1` | 可用 |
| `easel_checkout` | PASS | `.runtime/easel-v030`（`v0.3.0`, commit `bb3c8ff0463f36c202454d74171682ba6e470cb1`） | 1071 verified blobs |
| `repo_layout` | PASS | `output_root = D:\AI-Outputs\X-SuperPlay-ContentOps\2026-11-12` | 产出物外部目录就绪 |

### 1.2 自动化测试与入口探针实测

- 全量仓检 `dev_check.py`：**曾观测退出 0**；本次审计阶段对 Phase 1/2 核心 8 个测试套件执行精确回归：
  ```text
  .venv\Scripts\python.exe -m pytest tests/test_minimax_native_tts.py tests/test_hyperframes_render.py tests/test_lint_copy.py tests/test_render_cards.py tests/test_deconstruct_reference.py tests/test_production_gates.py tests/test_skill_router_capabilities.py tests/test_default_narration.py -q
  -> ERROR tests/test_minimax_native_tts.py::test
  -> 127 passed, 1 error in 6.46s (PYTEST_EXIT:1)
  ```
  **实测缺陷现场**：`tests/test_minimax_native_tts.py:49-51` 定义了自定义收集装饰器 `def test(fn):`，命名以 `test` 开头导致 `pytest` 将其误判为测试函数并因缺少 `fn` fixture 报错（需通过 `python tests/test_minimax_native_tts.py` 或重命名装饰器规避）。
- **损坏脚本入口现场**：
  ```text
  .venv\Scripts\python.exe scripts/build_evidence_package.py --help
  -> Traceback ... File "D:\Projects\X-SuperPlay-ContentOps\scripts\build_evidence_package.py", line 32
  -> import build_evidence_cover
  -> ModuleNotFoundError: No module named 'build_evidence_cover' (EXIT:1)
  ```

---

## 二、项目拓扑与功能可用性盘点

### 2.1 目录与资产拓扑

仓库根目录共 26 个子目录，核心分层如下：

| 目录 | 定位 | 关键内容 / 现状 |
|---|---|---|
| `scripts/` | CLI 入口与工作流脚本（133 个文件） | 涵盖 `make_content.py`、`produce_video.py`、`m5_production.py`、`render_hyperframes.py`、`lint_copy.py`、`synthesize_narration.py`、`render_cards.py`、`graphic_*`、`deconstruct_reference.py`、`run_v1.py` 等 |
| `src/contentops/` | 核心 Python 领域包 | 子包：`accounts/`、`content_kernel/`、`easel/`、`evidence/`、`graphic/`、`gzh/`、`media/`、`platforms/`、`publish/`、`skills/`、`workflow/`、`x/` |
| `templates/` | **锁定渲染模板**（未跟踪增量主力） | `templates/video/{tech-demo-pip,insight-cards}/{index.html,schema.json}`；`templates/carousel/{schema.json,render_cards.mjs,editorial-warm,tech-card-clean}`；`templates/blueprints/README.md` |
| `config/` | 账号 DNA、平台与规范 | `config/accounts/*.json`（3 个账号）、`config/accounts/prompts/*.prompt.md`（3 份）、`config/platforms/{graphic,video}-platforms.yaml`、`config/voice_samples/ai_cliche_rules.json`、`config/docs/doc-freshness.json`、`config/governance/branch-registry.json` |
| `skills/` | 仓库自有 Skills | `x-high-engagement-copywriter/`、`x-organic-growth-operator/`、`x-superplay-huashu-motion/`（已在 `skill-registry.json` 禁用） |
| `extensions/` | 运行时扩展与禁用引擎遗产 | `animation-remotion/`（含 9 个 `.tsx` 组件与 `node_modules/`）、`motion-canvas/`、`contentops-gates/`、`easel-workbench/` |
| `runtime/` | 运行时锁文件与能力注册表 | `skill-registry.json`、`easel-pins.json`、`easel-runtime*.json`、`huashu-motion.lock.json`、`remotion.lock.json`、`manim.lock.json`、`motion-canvas.lock.json`、`gzh-runtime.lock.json`、`media-use-*.json` |
| `assets/` | 本地公共音效资源 | `assets/sfx/{generate_sfx.py,pop_crisp.wav,thud_low.wav,tick_mech.wav,whoosh_soft.wav}` |
| `projects/` | 项目实例与验收样例（34 个目录） | 含 `e2e-*`、`easel-*`、`m5-*`、`bundle-*`、`x-superplay-*` 等；多数缺失 gitignored `assets/` 导致部分历史样例残缺 |
| `tests/` | pytest/unittest 套件（129 个 `test_*.py`） | 全量受 CI 与 `dev_check.py` 检查 |
| `.runtime/` / `vendor/` | 本地外部依赖运行时（gitignored） | `.runtime/easel`、`easel-v030`、`huashu-motion`、`sau`、`trendradar`、`wechatsync-*`；`vendor/wechatpy` |

### 2.2 核心模块可用性裁决矩阵

| 模块 / 入口 | 代码证据 | 当前真实状态 | 问题与限制说明 |
|---|---|---|---|
| **统一门禁入口** `scripts/make_content.py` | `scripts/make_content.py:250-296`；`scripts/production_gates.py:55-71,420-462` | **部分跑通（图文可走，视频 HyperFrames 必阻断）** | 9 项视频预检门禁完整；`runtime_readiness` 对 `motion=hyperframes` 放行（`production_gates.py:443-445`），但随后调用 `produce_video.produce()` → `m5_production.stage_motion()` 因不支持 `hyperframes` 报错退出（`m5_production.py:754-755`）。 |
| **M5 视频编排主链** `scripts/m5_production.py` + `scripts/produce_video.py` | `scripts/m5_production.py:725-770,1291-1510,1940-1982,2505-2600` | **半成品 / 架构分裂** | `stage_narration` 已可调 MiniMax 原生 T2A 并合成 `word_timestamps.json`（`1386-1501`）；但 `stage_motion` 只认 Huashu/Remotion/Manim/MotionCanvas（`751-756`），`stage_compose` 硬编码调用 `assemble_easel.run()`（`1947`），`stage_visual_qc` 强依赖 Huashu `film_gate.py`（`2555-2587`）。 |
| **Phase 1 HyperFrames 渲染器** `scripts/render_hyperframes.py` | `scripts/render_hyperframes.py:77-80,285-350,560-585` | **独立模块跑通，未接入主链** | `build_timeline` / `validate_timeline` / `hydrate_composition` / `render_from_timeline` CLI（`--help` 退出 0）功能完整；硬伤：① 未被 `m5_production.py` 调用；② `GSAP_CANDIDATES` 从 gitignored `.runtime/huashu-motion/` 复制 `gsap.min.js`（`77-80`）；③ 字体硬编码 `C:/Windows/Fonts`（`572-573`）。 |
| **文案防套话与 CUE 编译器** `scripts/lint_copy.py` | `scripts/lint_copy.py:275-335,395-425` | **独立工具跑通，资产绑定空缺** | 可独立解析 `[CUE: pip\|card\|highlight ...]` 与反 AI 套话规则（`config/voice_samples/ai_cliche_rules.json`），但默认媒体路径硬编码为 `projects/easel-review/sources/screenshots/14-easel-skills-dir.png`（`289,409`），且未强制联动项目 `sources/assets.json`。 |
| **MiniMax 原生 TTS 合成器** `scripts/synthesize_narration.py` + `src/contentops/media/minimax_native_tts.py` | `scripts/synthesize_narration.py:1-609`；`src/contentops/media/minimax_native_tts.py:1-667` | **可真实调用**（本机已验证 `--list-voices`） | 直接请求 `POST /v1/t2a_v2` 并提取 `extra_info.word_timestamps`。`synthesize_narration.py:300-322` 的 `recheck()` 仍硬编码 `projects/easel-review/script/narration.txt`。 |
| **V1 遗留视频入口** `scripts/run_v1.py` | `scripts/run_v1.py:119-166,271,359-432,457-511` | **遗留运行路径（存在静默降级）** | `easel` 引擎默认 `voice_provider="edge"` 调 Edge TTS；`fallback` 引擎采用 `SAPI -> espeak -> 静音` 静默吞异常回退且画幅时长硬编码。 |
| **B-roll / 证据打包旧脚本** `scripts/plan_broll.py`、`scripts/build_evidence_package.py`、`scripts/audio_first_plan.py` | `scripts/plan_broll.py:255-355`；`scripts/build_evidence_package.py:32-33,106`；`scripts/audio_first_plan.py:48-56` | **已过时 / 损坏** | `plan_broll.py` 强制写入 `backend: remotion` 并钳位 `[2.0, 8.0]`s；`build_evidence_package.py` 导入缺失的 `build_evidence_cover`、`build_evidence_cut`、`derive_variants`，执行即 `ModuleNotFoundError`（EXIT:1）；`audio_first_plan.py` 依赖缺失的 `build_evidence_package.py` 组装。 |
| **标杆拆解脚本** `scripts/deconstruct_reference.py` | `templates/blueprints/README.md:1-15` | **工具可用，流水线手工断档** | FFmpeg 抽帧与基础骨架 Blueprint 生成可用；未提供从 `*.blueprint.json` 自动实例化为 `templates/video/` 新模板的代码，需人工编写 HTML/JSON。 |
| **图文轮播卡渲染器** `scripts/render_cards.py` + `templates/carousel/render_cards.mjs` | `scripts/render_cards.py:1-70,175-235`；`templates/carousel/render_cards.mjs:1-30` | **核心模式可跑通，存在强环境硬编码** | `--cards-json` 模式（`editorial-warm`/`tech-card-clean` + Playwright 溢出口控）工作正常；但 `render_cards.mjs:12-13` 硬编码 `D:/Toolchains/npm-global/...`，`render_cards.py:197` 硬编码 `C:/Windows/Fonts`，且未在 `make_content._produce_graphic` 中自动串联。 |
| **图文打包与平台草稿** `src/contentops/graphic/package.py`、`scripts/wechat_draft.py`、`scripts/graphic_deliver.py` | `src/contentops/graphic/package.py:1-100`；`scripts/wechat_draft.py:1-100`；`scripts/graphic_deliver.py:1-100` | **可跑通（人工/草稿半自动）** | `package.py` 严格执行文件哈希、版权、ALT、生成回执门禁；`wechat_draft.py` 仅创建草稿箱且依赖当前 `.venv` 可能未装的 `optionaldict`/`xmltodict`（`92-99`）；`graphic_deliver.py` 通过 `wechatsync` 浏览器扩展桥投递草稿，依赖人工登录态。 |
| **设计路由与技能路由** `scripts/design_router.py`、`scripts/skill_route.py` | `scripts/design_router.py:49-85`；`scripts/skill_route.py:56-187` | **可用但契约薄弱** | `skill_route.py` Allowlist 过滤生效（`ALLOWLIST_ONLY = True`，`active_total=4` 个可解析能力，`hyperframes` 状态 `VERIFIED`）；`design_router.py` 仅校验人工批复并算目标字数/时长分布，不输出配色/版式/模板选择。 |

---

## 三、DIA（Nari Labs Dia）完整性专项核查

### 3.1 核查结论

> **最终裁决：DIA 在当前仓库与本地运行环境中完全不存在（0 / 6 层就位），既未部分安装，也无法以任何方式进行本地或端到端调用。**

### 3.2 六层核查证据与实测命令输出

| 检查维度 | 检查范围 | 实测结果 |
|---|---|---|
| **1. 仓库代码/配置/文档** | `scripts/` `src/` `config/` `docs/` `runtime/` `skills/` `extensions/` `templates/` 全文搜索 | **0 处匹配**（`rg` 退出码 `1`） |
| **2. Python 依赖与包** | `.venv\Scripts\python.exe` 内置/已安装包检索 | `find_spec('dia') -> None`，`find_spec('dia_tts') -> None` |
| **3. CLI 可执行命令** |系统 `PATH` 与 `.venv\Scripts` 检查 `dia` | `Get-Command dia` 返回空（不存在） |
| **4. 环境变量与 `.env`** | 当前会话 `Env:` 与仓库 `.env` 键名扫描 | 无任何 `DIA_*` 变量（仅存在 `CONTENTOPS_*`、`MINIMAX_*`、`SILICONFLOW_API_KEY`） |
| **5. MCP 服务配置** | `~\.claude.json`、`~\.gemini\config\mcp_config.json` | `~/.claude.json` 仅有 `['MiniMax']`；`mcp_config.json` 为空（`JSONDecodeError` char 0） |
| **6. Skills 注册表** | `runtime/skill-registry.json` 与 `scripts/skill_route.py --capabilities --json` | `total: 6`（`media-use`, `x-superplay-huashu-motion`[已归档], `contentops-remotion-clips`[已归档], `hyperframes` 等），无 DIA |

实际执行的检查命令与原始输出：

```powershell
=== DIA repo search ===
rg -n -i "\bdia\b|nari-labs|dia-tts|dia_tts|dia2|dia1" scripts src config docs runtime skills extensions templates 2>&1
RG_EXIT:1

=== DIA env/cli/pkg ===
Get-Command dia -ErrorAction SilentlyContinue | Out-String -> (empty)
.venv\Scripts\python.exe -c "import importlib.util; print('venv dia:', importlib.util.find_spec('dia'), 'dia_tts:', importlib.util.find_spec('dia_tts'))"
venv dia: None dia_tts: None

Get-ChildItem Env: | Where-Object { $_.Name -match 'DIA|MINIMAX|SILICONFLOW|EASEL|HYPERFRAMES|CONTENTOPS' }
CONTENTOPS_GZH_ROOT=<SET len=62>
CONTENTOPS_XHS_ROOT=<SET len=62>
MINIMAX_API_KEY=<SET len=125>

=== .env key names only ===
CONTENTOPS_OUTPUT_ROOT
MINIMAX_CLONE_KEY
CONTENTOPS_MINIMAX_BASE_URL
SILICONFLOW_API_KEY
```

---

## 四、TTS 调用点盘点与静默降级（Windows SAPI / Edge TTS）根因排查

### 4.1 历史回执与本机连通性实证

扫描 `projects/**/receipts/narration.json`，**全部 9 份现存回执均使用 Windows SAPI 合成**，没有任何一份由 MiniMax 产生：

```text
projects\bundle-dual-line-video\receipts\narration.json      => engine=windows_sapi voice=Microsoft Huihui Desktop (zh-CN) voice_provider=sapi
projects\e2e-h3-receipt\receipts\narration.json              => engine=windows_sapi voice=Microsoft Huihui Desktop (zh-CN) voice_provider=sapi
projects\e2e-p2-fi-video\receipts\narration.json             => engine=windows_sapi voice=Microsoft Huihui Desktop (zh-CN) voice_provider=sapi
projects\e2e-rag-hybrid-motion-preview\receipts\narration.json => engine=windows_sapi voice=Microsoft Huihui Desktop (zh-CN) voice_provider=sapi
projects\e2e-rights-audit\receipts\narration.json            => engine=windows_sapi voice=Microsoft Huihui Desktop (zh-CN) voice_provider=sapi
projects\e2e-voice-entitlement\receipts\narration.json       => engine=windows_sapi voice=Microsoft Huihui Desktop (zh-CN) voice_provider=sapi
projects\m5-easel-pin\receipts\narration.json                => engine=windows_sapi voice=Microsoft Huihui Desktop (zh-CN) voice_provider=
projects\m5-media-use\receipts\narration.json                => engine=windows_sapi voice=Microsoft Huihui Desktop (zh-CN) voice_provider=
projects\_local\e2e-p2-fi-video\receipts\narration.json       => engine=windows_sapi voice=Microsoft Huihui Desktop (zh-CN) voice_provider=sapi
```

与此同时，本机 MiniMax 账号下**克隆音色库存是真实可用的**：

```json
.venv\Scripts\python.exe scripts/synthesize_narration.py --list-voices
{
  "status": "OK",
  "count": 2,
  "voices": [
    {
      "voice_id": "moss_audio_3f811ad6-c5e8-11f1-b75a-46ff53cb9e58",
      "description": [],
      "voice_name": "",
      "created_time": "2026-10-12"
    },
    {
      "voice_id": "founder_primary_v1",
      "description": [],
      "voice_name": "",
      "created_time": "2026-10-12"
    }
  ]
}
```

### 4.2 全仓 TTS 调用点清单

| 文件与行号 | 调用路径 / 引擎 | 错误处理策略 | 说明 |
|---|---|---|---|
| `scripts/run_v1.py:125-166` | `synth_voice_wav()`：Windows SAPI (`System.Speech`) → `espeak` → 静音 PCM WAV | **静默吞异常降级**（`except Exception: pass`） | 失败不中断，最终可产出全静音音频。 |
| `scripts/run_v1.py:271,359-370,432` | `run_easel()`：默认 `voice_provider or "edge"` → `.runtime/easel/.../tts.py --engine edge`（`zh-CN-YunxiNeural`） | 无 MiniMax 接入 | 运行 `run_v1.py` 即默认走 Edge TTS。 |
| `scripts/m5_production.py:1291-1510` | `stage_narration()`：`provider=="minimax"` 分支（优先调 `synthesize_native_with_timestamps`，当设了 `CLI_ENV_VAR` 时走 `MiniMaxMPlanProvider`） | **快速失败**（`raise M5Blocked(...)`） | `stage_narration` 在未提交版本已接入原生 MiniMax；但若显式传 `narration_provider="sapi"` 仍可走 Windows SAPI。 |
| `scripts/synthesize_narration.py` | 独立 CLI：直接调 `POST /v1/t2a_v2` 合成 + `--list-voices` | 快速失败 | 仅在独立调用或新版 `m5_production.py` 时触发。 |
| `src/contentops/media/minimax_native_tts.py` | 原生 CN HTTP `POST /v1/t2a_v2` 适配器 | 单次请求，禁止重试与 fallback | 专门用于绕过 `mmx-cli` 缺陷。 |
| `src/contentops/media/minimax_speech.py` | 通过 `mmx-cli` 调 MiniMax M Plan | 无 fallback，但受制于 CLI 缺陷 | 当设置 `CLI_ENV_VAR` 时被 `m5_production.py:1436` 调用，**无 `word_timestamps` 输出**（`line_words.append([])`，L1466）。 |
| `scripts/produce_video.py:854` | CLI `--narration-provider` | 参数枚举过时 | 仍暴露 `choices=("sapi", "existing", "minimax")`。 |
| `scripts/production_gates.py:69` & `scripts/make_content.py:266-280` | `NARRATION_CHOICES = ("minimax-clone", "sapi")` | `make_content.py:277-280` 拦截 `sapi` | `production_gates` 枚举未移除 `"sapi"`，靠 `make_content.py` 运行期再报错拦截。 |

### 4.3 为什么系统一直在用本地 Windows/Edge 配音而非 MiniMax 克隆音色？（四重根因）

1. **老入口与旧回执的历史原因**：`scripts/run_v1.py` 始终默认 `edge-tts`（`run_v1.py:432`）或静默 `SAPI -> espeak -> 静音`（`run_v1.py:125-166`）；而 M5 流程在 `HEAD`（`3b2fec9`）之前，由于门禁（`production_gates.py:69`）与 CLI 参数（`produce_video.py:854`）长期允许并默认 `"sapi"`，导致全部 9 个测试/黄金项目回执均生成为 `windows_sapi`。
2. **`HEAD` 基线配置与 `mmx-cli` 调用链断裂（使之前接入 MiniMax 频繁失败/被迫切回 SAPI）**：
   - 在已提交 `HEAD` 中，账号 DNA 仅填了 `"voice_alias": "founder_primary_v1"` 而缺失真实 `"voice_id"`（仅在当前未提交的工作区改动中才向 `config/accounts/x-superplay-1024.json:266` 与 `x-superplay-future-intelligence.json:274` 补入了 `"voice_id": "moss_audio_3f811ad6-c5e8-11f1-b75a-46ff53cb9e58"`）；
   - `m5_production.py` 在 `HEAD` 中通过 `MiniMaxMPlanProvider` 调用 `mmx-cli` 1.0.27。如 `src/contentops/media/minimax_native_tts.py:11-54` 文档与取证所述，该 CLI 存在结构性缺陷：**忽略进程注入的 `MINIMAX_API_KEY` 环境变量**（强制读取 `~/.mmx/config.json`）、Base URL 与余额查询 Host 不一致、把上游错误折叠为 `HTTP 200`、且无法输出 `word_timestamps`。
3. **环境变量与 `.env` 的脆弱性**：仓库 `.env` 中仅配置了 `MINIMAX_CLONE_KEY` 与 `CONTENTOPS_MINIMAX_BASE_URL`（见第 3.2 节输出），**没有配置 `MINIMAX_SUBSCRIPTION_KEY` 或 `MINIMAX_API_KEY`**。当前能调通 `--list-voices` 完全依赖宿主终端/IDE 运行时注入了 `MINIMAX_API_KEY`（`len=125`）；一旦脱离该宿主环境或单独跑未提前加载正确变量的脚本（例如 `production_gates.py:428-432` 直接检查 `MINIMAX_SUBSCRIPTION_KEY` / `MINIMAX_API_KEY`），即会失败或迫使操作者退回 `--narration-provider sapi`。
4. **未提交改造尚未闭环**：即便工作区未提交代码已在 `m5_production.py:1386-1501` 接入原生 `POST /v1/t2a_v2` 并能产出 `word_timestamps.json`，但下游 `stage_compose` 仍未对接 `render_hyperframes.py`，导致包含 MiniMax 克隆音色 + 字级时间戳的完整视频产出链路在工作区里仍处于“半接入”状态。

---

## 五、动效 / 视频 / 图文 Skill 与指令漂移排查

### 5.1 现有 Skill、Prompt 与规则清单

| 类别 | 位置 | 当前管控状态 |
|---|---|---|
| **仓库级规则** | `AGENTS.md` | 强制单引擎 `HyperFrames`、单音源 `MiniMax T2A v2`、禁止自由写 CSS（视频/图文锁定模板）、Allowlist-Only Skills、小红书仅视频 |
| **能力注册表** | `runtime/skill-registry.json`（由 `scripts/skill_route.py` 执行） | `active_total=4`（含 `media-use`、`hyperframes` 等）；已将 `x-superplay-huashu-motion`、`contentops-remotion-clips` 标为 `ARCHIVED_ENGINE` |
| **仓库 Skills** | `skills/x-high-engagement-copywriter/SKILL.md`、`skills/x-organic-growth-operator/SKILL.md`、`skills/x-superplay-huashu-motion/SKILL.md` | 前两者聚焦 X 平台（均显式声明仅作建议/手发，无执行权）；后者已归档禁用 |
| **禁用引擎扩展** | `extensions/animation-remotion/SKILL.md`、`extensions/motion-canvas/` | `AGENTS.md` 第 5 条已宣布归档禁用，但代码与 `node_modules` 仍驻留且被部分脚本引用 |
| **账号 DNA 与 Prompts** | `config/accounts/{x-superplay-1024,x-superplay-future-intelligence,x-superplay-english}.json` 与 `config/accounts/prompts/*.prompt.md` | 含视觉色板、配比、声线、平台与渲染引擎声明 |
| **宿主共享 Skills**（`C:\Users\Administrator\.agents\skills\`） | Allowlist 17 项：`hyperframes*` (7)、`reverse-any-video`、`style-sampling`、`media-use`、`x-superplay-*` (5)、`ian-xiaohei-*` (2)；另有非白名单如 `huashu-art-motion`、`jacky-motion` | `skill_route.py:72-107` 在路由器层面过滤，但无法物理阻止宿主 LLM 直接读取本地共享 Skill 目录 |

### 5.2 规则冲突矩阵（指令漂移证据）

| 冲突主题 | 规则方 A（现行基线 / `AGENTS.md`） | 规则方 B（漂移源） | 导致后果 |
|---|---|---|---|
| **唯一视频渲染引擎** | `AGENTS.md` 规则 5 + `config/accounts/x-superplay-1024.json:128`（`motion_profile.backend: "hyperframes"`）+ `skill-registry.json` | 1. `config/accounts/x-superplay-1024.json:277` & `x-superplay-future-intelligence.json:285`：`render.engine: "easel"`<br>2. `config/accounts/prompts/x-superplay-1024.prompt.md:64`：要求输出 `easel.yaml`<br>3. `scripts/m5_production.py:749-755,1940-1947`：只允许 Huashu/Remotion/Manim/MotionCanvas，合成调 `assemble_easel.run()`<br>4. `scripts/plan_broll.py:297,312-320,342-345`：硬写 `backend: remotion`<br>5. `x-superplay-design-direction/SKILL.md:27,33`：**“HyperFrames remains a scene renderer, never the episode-wide visual owner”**（主张 Remotion/Manim）<br>6. `x-superplay-broll-production/SKILL.md:137`：**“let Remotion own the editable master composition/timeline; let HyperFrames provide only its transparent overlay”** | **主链路自相矛盾**：`make_content.py` 按 `hyperframes` 放行后，在 `m5_production.py` 必报 `unsupported motion backend 'hyperframes'`；Agent 读到旧 Prompt/Skill 会继续生成 Remotion/Easel 配置而非 HyperFrames `timeline.json`。 |
| **画面类型占比** | `config/accounts/x-superplay-1024.json:97-109`：**70% 录屏 + 25% 矢量动画 + 5% 对比卡片** | `config/accounts/prompts/x-superplay-1024.prompt.md:42`：**65% 裁剪录屏 + 30% 动态矢量框图 + 5% 对比信息卡片** | 同一账号的 JSON 规范与 Prompt 指令口径不一致。 |
| **CSS 禁用红线执行** | `hyperframes/SKILL.md` & `templates/video/tech-demo-pip/schema.json:19`（明确禁止 `backdrop_filter`、渐变、旋转抖动） | `templates/video/tech-demo-pip/index.html:84` 使用 `filter: blur(var(--dof))`；`index.html:418` 使用 `box-shadow: 0 36px 90px ...`；同时 `scripts/render_hyperframes.py:61-70` 的 `FORBIDDEN_CSS_TOKENS` 未检测 `filter: blur`、`box-shadow` 或 SVG `<radialGradient>` | 锁定模板自身已违规使用 CSS 模糊与重阴影，且静态扫描存在绕过盲区。 |
| **视觉质检归属** | `AGENTS.md` 规则 5 归档禁用 `huashu-art-motion` | `scripts/m5_production.py:2512,2554-2587`（`stage_visual_qc`）硬性定位 Huashu 运行时执行 `film_gate.py` | 即使停用 Huashu 渲染，M5 视觉质检仍被 Huashu 未归档脚本卡死。 |

### 5.3 依赖大模型自由发挥导致的审美失控点

1. **图文插画提示词完全无结构化契约**：`ian-xiaohei-illustrations` + `scripts/graphic_generate.py:49-51` 仅接收任意 UTF-8 `--prompt-file` 或技能 JSON，仓库侧 `validate_prompt` 只做基础安全/非空校验，**没有对配色十六进制值、禁用渐变/阴影、主体留白比例或 IP 一致性进行机器校验**，出图风格完全依赖每次会话大模型临场发挥。
2. **`design_router.py` 未锁死视觉样式**：`scripts/design_router.py:74-84` 仅输出受众、写作策略、画幅比例和单句平均时长（`duration`），**不输出选定的 HyperFrames 模板 ID、轮播皮肤或调色板签名**；“选什么模板/如何设计分镜视觉”仍交由模型自由决定。
3. **参考视频拆解未直通模板**：`scripts/deconstruct_reference.py` 与 `templates/blueprints/README.md:7-15` 仅生成结构骨架 JSON 和多模态分析 Prompt，新增版式仍需人工或 AI 现场重写 `index.html` CSS/GSAP。
4. **卡片文案长度无自适应排版/预检拆分**：`templates/carousel/schema.json` 与 `scripts/render_cards.py` 只在 Playwright 浏览器渲染阶段捕获 DOM 溢出并报错（Exit 4），生成 `cards.json` 时依赖大模型自行估算字数与条数，极易因标题或 bullet 偏长导致整批阻塞。

---

## 六、音画同步与图文能力缺口

### 6.1 当前渲染引擎如何计算每个画面时长？（5 条路径对比）

| 路径 | 时长计算机制 | 是否脱离音频时间戳 | 具体缺陷与代码证据 |
|---|---|---|---|
| **1. `scripts/render_hyperframes.py`（Phase 1 新引擎）** | **Beat 起点与字级时间戳绑定；PiP 固定时长** | **部分脱离**：Beat 起点对齐，PiP 终点脱离 | `build_timeline()`（`285-350`）读取 MiniMax `word_timestamps.json`（由 `m5_production.py:1483-1492` 按拼接 `SILENCE_SECONDS=0.28` 偏移合并），用 `align_keyword_ms(trigger_keyword)` 算出 Beat 的 `start_ms` 并切分上一段 `end_ms`；但 `pips` 仅以触发词为起点，持续时间硬编码 `int(pip.get("duration_ms") or 3200)`（`335`；`lint_copy.py:312` 硬编码 `3400`），且该引擎**目前尚未接入 `m5_production.py`**。 |
| **2. `scripts/run_v1.py`（`fallback` 诊断引擎）** | **完全硬编码脚本时长** | **是（100% 脱离）** | 直接用 `DEFAULT_SCRIPT_LINES` 的写死秒数 `(5, 7, 8, 7, 6, 7)` 作为 `ffmpeg -t` 输入卡片时长，与真实 SAPI 配音 WAV 时长无关。 |
| **3. `scripts/assemble_easel.py`（当前 M5 实际合成器）** | **按 Shot 字段或整段均分** | **常脱离（无词级精度）** | `_caption_srt()`（`98-145`）当 `shot.get("duration")` 缺失时，用 `ffprobe` 测配音总时长后做机械均分 `max(1.0, total / len(shots))`；依赖人工预填的 per-shot 估算时长。 |
| **4. `scripts/plan_broll.py`（旧 B-roll 规划器）** | **口播句时长强行钳位 `[2.0, 8.0]s`** | **部分脱离（截断失真）** | `duration = min(MAX_CLIP_S, max(MIN_CLIP_S, round(slot["duration"], 3)))`（`266`），且强制输出 `backend: remotion`。超过 8 秒的口播片段会导致画面提前切走或时间轴错位。 |
| **5. `scripts/audio_first_plan.py`（V2 音频先行切分）** | **按整句 WAV 时长拆为 `<=3000ms` 视图** | **无字级/关键词对齐** | 依赖 `synthesize_narration.py` 测句长，受限于固定上限 `MAX_HOLD_MS = 3000` / `MIN_READING_MS = 2500`（`54-56`），无关键词触发能力；下游 `build_evidence_package.py` 已因缺模块而损坏（EXIT:1）。 |

### 6.2 图文生成现状与核心缺失环节

1. **已有能力边界**：
   - **确定性轮播卡引擎**：`scripts/render_cards.py --cards-json` 支持 `editorial-warm` 与 `tech-card-clean` 两套皮肤、`3:4`（1080×1440）与 `16:9`（1200×675）两种比例、`cover/hook/points/compare/screenshot/ending` 六类页型，并通过 Playwright 校验 DOM 是否溢出容器。
   - **打包与交付**：`src/contentops/graphic/package.py` 实现证据链、版权、ALT、AI 生成标识与人工复核门禁；`scripts/wechat_draft.py` 支持公众号草稿箱投递；`scripts/graphic_deliver.py` 支持通过 WeChatSync 浏览器扩展投递多平台草稿。
   - **平台策略边界**：按 `AGENTS.md` 与 `scripts/graphic_workflow.py:14-17`，小红书图文线已刻意删除（仅保留 `xiaohongshu_video` 视频目标）。
2. **核心缺失环节**：
   - **流程割裂未串联**：`scripts/make_content.py:211-246`（`_produce_graphic`）仅调用 `build_package` 与可选的 `article-gzh.html` 校验，**并未自动驱动 `render_cards.py --cards-json` 渲染组图或驱动 `graphic_long_image.py` 生成长图**，图文渲染与打包仍是人工拼装多条命令。
   - **环境可移植性硬编码**：`templates/carousel/render_cards.mjs:12-13` 硬编码搜寻 `D:/Toolchains/npm-global/...` 下的 `playwright`；`scripts/render_cards.py:197`（及 `render_hyperframes.py:573`）硬编码拷贝 `C:/Windows/Fonts/{msyh.ttc,consola.ttf}`，在跨机器或 Linux CI 渲染节点缺少回退。
   - **素材与构图自动化缺失**：`scripts/lint_copy.py:289,409` 在视频 CUE 编译时默认占位图硬编码指向 `projects/easel-review/sources/screenshots/14-easel-skills-dir.png`，未读取项目自身 `sources/assets.json`；图文线配图则依赖人工事先生成并填写 `graphic-input.json`。
   - **公众号依赖缺口**：`scripts/wechat_draft.py:92-99` 需要 `wechatpy` 的传输层依赖 `optionaldict` / `xmltodict`，当前运行仍需确认所在 venv 依赖完整与服务器 IP 白名单（`40164`）。
   - **审美/样式丰富度受限**：目前仅 2 套卡片皮肤与 2 套视频模板，且无“字号微调/多页自动拆页”机制应对文案溢框，超限即直接拒渲染。

---

## 七、分阶段重构改动清单（不改动当前业务代码，仅作执行蓝图）

### P0：止血（消除必崩链路、静默降级与门禁矛盾）

1. **打通 `make_content.py` → `m5_production.py` 的 HyperFrames 主链断链**：
   - 在 `scripts/m5_production.py:72-83,744-760` 允许 `hyperframes` 后端，并将 `stage_compose`（`1940-1982`）按 `motion.backend == "hyperframes"` 路由至 `scripts/render_hyperframes.py`（消费 `stage_narration` 已生成的 `word_timestamps.json` + 音频 + CUE 编译后的 `plan/timeline`）；
   - 将 `stage_visual_qc`（`2505-2600`）从强依赖 `.runtime/huashu-motion/scripts/film_gate.py` 解耦，改为内置 `qc_visual.py` 帧采样 + `qc_video.py` 音画/静帧技术门禁，使 Huashu 运行时彻底可移除。
2. **清除 TTS 静默降级路径与过时参数枚举**：
   - 将 `scripts/run_v1.py` 明确标为 deprecated 并禁用默认 `edge-tts` / `synth_voice_wav()` 吞异常静音回退；
   - 统一 `scripts/produce_video.py:854` 与 `scripts/production_gates.py:69`，移除生产枚举中的 `"sapi"`；在 `docs/RUNBOOK.md` 与 `.env.example` 中显式规范 `MINIMAX_SUBSCRIPTION_KEY` / `MINIMAX_API_KEY` 配置方式，避免依赖 IDE 隐式注入。
3. **清理损坏入口与 pytest 用例误判**：
   - 修复或显式归档已无法导入运行的 `scripts/build_evidence_package.py`（缺失 `build_evidence_cover`/`build_evidence_cut`/`derive_variants`）及与其强耦合的 `scripts/audio_first_plan.py` 提示；
   - 将 `tests/test_minimax_native_tts.py:49` 的 `def test(fn)` 重命名为 `_register_test(fn)`（或改用标准 `pytest` 函数命名），消除 `pytest` 执行时的 `fixture 'fn' not found` 报错。
4. **移除硬编码环境/示例路径**：
   - `scripts/render_hyperframes.py:77-80` 不再依赖 gitignored 的 `.runtime/huashu-motion/` 提供 `gsap.min.js`，改为仓库受控路径或本地 `node_modules/gsap` 锁版本提供；
   - `scripts/lint_copy.py:289,409` 移除 `projects/easel-review/...png` 默认占位回退，缺失 `sources/assets.json` 真实媒体绑定时应 Fail-Closed 提示具体 `asset_id`；
   - `scripts/synthesize_narration.py:300-322` 移除 `projects/easel-review/...` 硬编码；`templates/carousel/render_cards.mjs:12-13` 改用标准 Node 包解析或 `npx` / `NODE_PATH`，去掉 `D:/Toolchains/...` 绝对路径。

### P1：核心链路（统一指令权威源 + 闭环音画同步与图文流水线）

1. **收回“多头规则”并统一 Single Source of Truth**：
   - 同步更新 `config/accounts/x-superplay-1024.json:277`、`x-superplay-future-intelligence.json:285` 与 `config/accounts/prompts/*.prompt.md`，将 `render.engine` 改写为 `"hyperframes"`，去掉 `easel.yaml` 产出要求，对齐配比数字（统一 70/25/5 或 65/30/5）；
   - 更新宿主/共享 Skill `x-superplay-design-direction/SKILL.md` 与 `x-superplay-broll-production/SKILL.md`，废除“Remotion/Manim 主导、HyperFrames 仅作透明叠层”的过期指令；
   - 修正 `templates/video/tech-demo-pip/index.html:84,418` 中违背约束的 `filter: blur(...)`、`box-shadow` 与 `<radialGradient>`，并在 `scripts/render_hyperframes.py:61-70` 补齐 `box-shadow`、`filter: blur`、`<linearGradient`、`<radialGradient` 检测。
2. **完善 Audio-First 精确音画同步**：
   - 扩展 `scripts/lint_copy.py` 与 `scripts/render_hyperframes.py`，让 PiP/B-roll 支持 `end_trigger_keyword`（终止词时间戳锚定），不再仅按 `3200ms`/`3400ms` 固定时长退场；
   - 让 `lint_copy.py` 直接读取项目 `sources/assets.json` 按 `asset_id` 或证据标注自动填充 `media_path` 与真实权利标签（`实测录屏` vs `概念示意`）。
3. **打通 `make_content.py` 图文渲染到打包闭环**：
   - 允许 `make_content.py`（或 `graphic_workflow.py`）在存在 `cards.json` 时自动调用 `scripts/render_cards.py --cards-json --account ...` 产出 PNG 组图并直接注册到 `graphic-input.json` / `graphic-package.json`，消除多命令手工拼接。
4. **提交或切分工作区未提交的 66 项改动**：
   - 将当前未提交的 Phase 1/2 增量（`render_hyperframes.py`、`lint_copy.py`、`render_cards.py`、`templates/`、账号 `voice_id` 等）按逻辑边界整理为可审查 PR 落地到受保护 `main`，结束“已提交代码与工作区状态不一致”的风险。

### P2：体验升级（审美确定性、模板扩展与跨平台可移植）

1. **扩展确定性模板库与拆解沉淀闭环**：
   - 完善 `scripts/deconstruct_reference.py` 到 `templates/video/<id>/` 的脚手架生成器（自动生成 `schema.json` + 合规 CSS 变量骨架 + 接入 `render_hyperframes.py` `SUPPORTED_TEMPLATES`）；
   - 让 `scripts/design_router.py` 真正输出选定模板 ID、皮肤（`editorial-warm` / `tech-card-clean` 等）与字数密度预算，而非让大模型自由摸黑。
2. **卡片智能缩字/分页预检与插画 Prompt 静态校验**：
   - 在 `scripts/render_cards.py` 加入字符/行数预算预检与超长自动换行/拆分建议，降低 Playwright 渲染期 Exit 4 返工率；
   - 为 `ian-xiaohei-illustrations` + `graphic_generate.py` 增加 Prompt 结构化模板与色板/构图关键词约束检查。
3. **跨平台字体与微信生态打包加固**：
   - 将字体查找逻辑抽为公共工具（支持 `CONTENTOPS_FONT_DIR`、项目随附开源字体及 Windows/Linux/macOS 多路径回退）；
   - 为 `wechat_draft.py` 在 `.venv` 中补齐/锁定 `optionaldict`、`xmltodict` 依赖声明并在 `doctor.py` 中纳入图文环境就绪检测。
