---
status: experiment
canonical: false
issue: "#550"
date: 2026-12-31
round: "Round 1 · Claude Code · claude-opus-5 · effort max"
---

# #550 Round 1：视频链路解耦、引擎调研与对拍初轮（2026-12-31）

> 口径：本轮按 [解耦实验设计](2026-12-31-decoupling-experiment-plan.md) 执行。所有「实测」均为 2026-12-31 在本机 worktree `feat/550-round2-material` 上跑出来的；没跑的写 `NOT_RUN`。样本均为内部实验样片，`production_ready: false`、`publish_authorized: false`，不是发布件。详细引擎调研原始笔记在本机 `.scratch/spikes/round1-research/`（gitignored，不入库）；本文件是入库的结论与证据表。

## 0. 结论摘要

1. **H1 证伪 / 缺失证据**：找不到用户认可的「定时 Codex 成片」身份（文件/SHA/出处）。v4.2（`d30ff809…`，30.40s/912 帧）仅作**临时对照，非基准**。
2. **解耦已落地（H3、H5、H7 成立）**：账号 DNA 不再选引擎，也不再否决显式选择；引擎注册表可扩展（内置 9 个 + `config/engines/*.json` + `register_engine()`）；`probe → render → compose` 同一契约与统一 receipt；未知引擎名报 `ENGINE_UNKNOWN`；无选择时返回 `unset`，管线不替用户选。
3. **同一 shot spec 不改代码跑了 2 个引擎**：`pillow-ffmpeg` 与 `hyperframes 0.10.75` 各自渲染了未来智能与 1024 的同一份 8 秒 shot spec（4 条可播放样片），统一 receipt 可对比。
4. **H2 初步支持**：同一份 spec 在两个引擎上都是「静态卡片 + 大段空白 + 少量动画」，两者都远低于参考片（见 §5）。引擎差（活跃度 4×）存在，但主导变量是 shot 内容模型（没有状态推进、没有真实素材），不是引擎。
5. **观感与技术达标分开**：4 条样片全部可解码、BT.709 完整、带旁白；但按 360px 静音看，两条链路都仍是 2–4.6 秒的近静止卡片，`video_eval` 全部 `FAIL`（8 秒短样片本就低于 45 秒时长下限，数值仅用于同口径比较）。

## 1. 假设清单验证（H1–H7）

| # | 假设 | 本轮结论 | 证据 |
|---|---|---|---|
| H1 | 用户认可的「定时 Codex 成片」可定位到具体 MP4 | **缺失证据** | 只读搜索 12-28…12-31 交付目录与 OPEN-TASKS、`D:\Temp\AI-Agents\codex\2026-12-30-550-*`、orca workspaces 的 mp4、`schtasks /query`，没有任何文件/回执/文档把某条成片标为创始人认可基准。候选（**均非批准**）：未来智能 v3-audio-first `5adaf10b…`（25.40s，「01:57 定时任务交付」）、1024 v4.1-tagged `6fe98781…`（25.43s，「06:58 定时任务交付」）。按设计改用 v4.2 作临时对照。 |
| H2 | 上一轮成片难看的主因在模板/分镜/素材，不在引擎 | **初步支持（待 Round 2 完整片再验）** | 同一 shot spec、同一版式在 pillow-ffmpeg 与 hyperframes 上产出同样的「静态卡片 + 中部约 40% 空白 + 无状态推进」；活跃帧 5.1% vs 20.5%（未来智能）、7.7% vs 15.4%（1024）；两引擎与参考片（74.0% / 65.1%）的差距远大于两引擎彼此的差距。 |
| H3 | 解耦后不改代码可切引擎（≥2 个） | **成立** | 同一命令形式 `python scripts/engine_render.py --engine <E> --spec <shot.json> --out-dir <dir>`；`--engine pillow-ffmpeg` 与 `--engine hyperframes` 各产出 2 条；新测试套件 9/9 通过；注册表扩展（`register_engine()`、`config/engines/*.json`）有测试覆盖。 |
| H4 | 连续画布类引擎比拼接式更能消除翻页感 | **未定（部分证据）** | 本轮 spec 没有状态模型，HyperFrames 只多做「条形生长 / 行淡入 / 游标」，活跃度是 pillow 的 4.0×（未来智能）和 2.0×（1024），但仍远低于参考。真正判据是「同一对象持续存在、状态逐秒推进」的 spec，留给 Round 2。 |
| H5 | 缺依赖在正确环节明确报错，不悄悄换路 | **成立** | 未设 `CONTENTOPS_HYPERFRAMES_CLI` 时 `--engine hyperframes` 返回码 2、`execution.state=BLOCKED`、错误 `RUNTIME_MISSING`、`receipt=null`（测试覆盖）；`probe_all` 对每个未安装引擎给出原因；M5 motion stage 在无引擎时写 `NOT_CONFIGURED` 并写明 `no motion engine selected …`，不再回落到 DNA；未知引擎名 `ENGINE_UNKNOWN`。 |
| H6 | 两账号各有最佳引擎/组合 | **未定** | 两账号都做了 8 秒代表段（§5），但两引擎的差异模式一致（HyperFrames 动得更多、两者都像卡片）。账号级差异要等完整候选（≥45s）与真实素材。 |
| H7 | DNA 视觉约束与引擎选择可分开 | **成立** | 两份 M5 账号 DNA 已删除 `visual.motion.motion_profile.backend`，只保留调色板/字幕语义/安全区；同一 spec 的 `palette`、`safe_area` 在两个引擎上都被读取并生效。解析结果记录 `dna_motion_recorded` 供追溯，但不参与选择。 |

## 2. 解耦落地（代码与契约）

### 2.1 新模块

| 文件 | 作用 |
|---|---|
| `src/contentops/media/engine_registry.py` | 引擎注册表：`EngineSpec(name, kind, family, contract, entry, version, probe_key)`；内置 9 个（huashu-art-motion、huashu-motion、remotion、manim、motion-canvas、hyperframes、pillow-ffmpeg、easel、ffmpeg）；`register_engine()/unregister_engine()` 与 `config/engines/*.json` 外部声明；`probe(name)` 返回 `{available, version, runtime_facts, note}`（不抛「缺失」异常，缺失是数据）；`require_engine()` 未知名抛 `ENGINE_UNKNOWN` |
| `src/contentops/media/shot_engine.py` | 引擎中立 shot spec（`contentops.shot-spec/v1`）：`shot_id, start_ms, duration_ms, width, height, fps, text, data, assets, caption_events, palette, safe_area, visual_goal, evidence_refs`；`validate_shot_spec()`；`render_pillow_frame()/pillow_base_image()`；`build_hyperframes_html()`；统一 receipt 构造 `build_receipt()`（`contentops.engine-receipt/v1`：`engine, engine_version, contract, shot_id, inputs_sha256, output{file,sha256,frames,duration_ms,width,height,fps}, command(脱敏主机路径), timing, warnings, human_review=NOT_RUN, production_ready=false, publish_authorized=false, execution_authorized=false`） |
| `scripts/engine_render.py` | 统一入口：`--list` 探测全部引擎；`--probe <engine>`；`--engine <E> --spec <shot> --out-dir <dir> [--output name] [--json]`；`--compose --clips … --audio … [--subtitles …] --out …`。同一份 spec 换引擎只改 `--engine`。Blocked 时输出 `{execution:{state:BLOCKED,error:CODE}}`，不替用户换引擎 |
| `tests/test_engine_registry.py` | 9 项离线契约测试（见 §6），已登记 `config/ci/test-suites.json` |

### 2.2 拆掉的绑定（逐条对设计 §3.2）

| 原绑定 | 现在 |
|---|---|
| `config/accounts/*.json` → `visual.motion.motion_profile.backend` | 已从 `x-superplay-1024.json`、`x-superplay-future-intelligence.json` 删除；profile 只留 grammars/palette 等视觉约束。（`x-superplay-english.json` 的 `video_motion.backend` 属 X_EDITORIAL 段，不在 M5 解析路径，未动。） |
| `motion_backend.resolve_motion_backend`：DNA 压过 intent、`MOTION_DNA_CONFLICT` | 优先级改为 `explicit none > project backend > intent backend > unset`；**DNA 不再作为来源**，仅写入 `dna_motion_recorded`；不再抛 `MOTION_DNA_CONFLICT`；未知名抛 `ENGINE_UNKNOWN: unsupported motion backend '<name>'`；`load_preflight_backend` 用注册表校验已记录引擎 |
| `production_gates.MOTION_CHOICES` 硬编码 5 名字 | 改为 `tuple(registered_names()) + ("none",)`；`apply_project_config()` 删除 DNA 冲突块，未知名以 `ENGINE_UNKNOWN` 拒绝；`write_intent()` 校验改为 `ENGINE_UNKNOWN`；`_dna_has()` 删除「account DNA has no motion_profile.backend」与 Huashu 不一致问题 |
| `animation_backend.KNOWN_BACKENDS` 硬编码 | 改为 `clip_contract_names()`（注册表 contract=clip）；`select_backend()` 未知名返回 `ENGINE_UNKNOWN`（消息文本仍含 `unsupported motion backend`） |
| `m5_account_dna._select_motion_backend` 只认 5+2 名单 | 任意已注册引擎可逐镜使用；未知名 `ENGINE_UNKNOWN` |
| `m5_motion_stage`：无默认后端即整段 `NOT_CONFIGURED`；只分派 5 个后端 | 无默认但镜级声明了引擎时可逐镜运行；新分支：注册表 `contract == "shot-spec"` 的引擎（hyperframes、pillow-ffmpeg 及未来外部引擎）走 `scripts/engine_render.py` 同一命令；`_validate_retained_motion_plan` 按 shot-spec 的 `duration_ms` 校验；一镜未指定引擎时报 `MOTION_ENGINE_UNSET` |
| `motion_planner.build_auto_plan` 要求 DNA 自带 Huashu backend | 只要求存在 motion_profile（视觉约束）；引擎由调用方显式传入（新增 `backend=` 参数），默认 `huashu-art-motion`（仅自动规划器自身产物），不支持其它自动规划时抛 `AUTO_MOTION_BACKEND_UNSUPPORTED` |
| `make_content.py` 交互默认 `huashu-art-motion` | 去掉默认值：非交互必须显式 `--motion`，交互时空白回答不再替人选 |

### 2.3 解耦证明（H3）

同一份 shot spec JSON（两份：`shot-spec-fi-8s.json`、`shot-spec-1024-8s.json`，随样片在交付目录）分别交给两个引擎，命令除 `--engine` 外完全相同：

```
python scripts/engine_render.py --engine pillow-ffmpeg --spec shot-spec-fi-8s.json --out-dir <dir> --output <name> --json
python scripts/engine_render.py --engine hyperframes   --spec shot-spec-fi-8s.json --out-dir <dir> --output <name> --json
python scripts/engine_render.py --compose --clips <clip> --audio <8s narration wav> --out <with-audio.mp4> --json
```

结果：4 条样片均 `execution.state=EXECUTED`、240 帧、8.000s、1080×1920、30fps、H.264 yuv420p、BT.709 三元组 + tv 限幅、含 AAC 旁白；receipt 由同一 `build_receipt()` 写出（§5 表）。全程没有按引擎修改任何代码或配置。

### 2.4 注册表探测结果（`--list`，不设环境变量 / 设置环境变量后）

| 引擎 | 默认 probe | 设环境变量后 | 备注 |
|---|---|---|---|
| huashu-art-motion | 不可用 | **available=true, 1.2.0**（共享 skill store 找到 1.2.0） | 需要项目输入（script/claims/assets）才可渲 |
| huashu-motion | 不可用 | version=0.3.1（`CONTENTOPS_HUASHU_MOTION_ROOT`） | 适配器仍需手动 film 授权，故 probe 保持 `available=false` |
| remotion | 不可用 | **available=true, ^4.0.551**（`CONTENTOPS_REMOTION_ROOT` 指向 `Toolchains/remotion/4.0.551`） | 仓库锁仍指向 `extensions/animation-remotion/node_modules`（缺失）；本轮未实渲 |
| manim | 不可用 | 不可用（锁里的 venv 路径已不存在） | 需重建隔离 venv（需授权安装） |
| motion-canvas | 不可用 | 不可用 | 无无头导出，仅编辑器导出 |
| hyperframes | 不可用 | **available=true, 0.10.75**（`CONTENTOPS_HYPERFRAMES_CLI`） | 本轮实渲 2 条 |
| pillow-ffmpeg | **available=true, Pillow 12.3.0 + ffmpeg/ffprobe** | 同左 | 本轮实渲 2 条 |
| easel | 不可用 | 不可用 | 本 worktree 无 `.runtime/easel-v030`；`resolve_easel --offline` = BLOCKED |
| ffmpeg（compose） | **available=true** | 同左 | 本轮 4 次 compose |

## 3. 引擎调研表（调研先行；来源与标注见本机原始笔记）

标注：`[厂]` 厂商自述（官方仓库/文档/发布页），`[社]` 社区经验（第三方博客/视频，本轮多数只读文本未逐页打开），`[测]` 本轮实测。

| 引擎 | 官方仓库 / 锁版本 | 本机实际 | 正常入口 | 最佳实践要点 | 已知坑（摘） |
|---|---|---|---|---|---|
| Easel v0.3.0 | github.com/ZJU-REAL/Easel 标签 v0.3.0，commit `bb3c8ff…`，Apache-2.0 `[厂]`；锁 `runtime/easel-pins.json`（tree digest `c26fc96a…`） | **未安装**：本 worktree/主仓/两 worktree 均无 `.runtime`；`resolve_easel --offline` BLOCKED `[测]`（与上一轮交接一致） | 上游 `setup.ps1` → `easel doctor/web`；本仓 `scripts/assemble_easel.py`、`run_v1.py --engine easel` `[厂]` | 官方 SKILL 把文本卡片当作静态幻灯片处理（`[厂]`）；官方字幕字体需显式 ASS 才能绑定 `[厂]` | 普通 SRT 字体回退到 ArialMT/微软雅黑；声画/字体字面高度需实测 `[测·上一轮]`；本机无 runtime 无法跑 |
| Easel v0.2.1 | 标签 v0.2.1，commit `3fe2d99…`；锁 `role=rollback`，`digest_status=not_recorded` `[厂]` | 未安装 `[测]` | 同上（回滚路径 `.runtime/easel`） | 同上 | 同上；无 tree digest 记录 |
| 现行 Pillow+FFmpeg 路线 | 无上游仓库；仓内脚本（v4.x/v5 隔离 spike）`[测]` | Pillow 12.3.0、ffmpeg 8.1.1、Python 3.13.15 `[测]` | 本轮 `scripts/engine_render.py --engine pillow-ffmpeg`（Pillow 逐帧 → ffmpeg rawvideo 管道） | ① 直接管 rawvideo 不要逐帧 PNG（[社] 搜索片段）；② 检查 ffmpeg 退出码与 stderr；③ 输出 yuv420p + BT.709 要用 `setparams` 滤镜（本轮实测：输出选项 `-color_primaries/-color_trc` 在本机 ffmpeg 8.1.1 未写入 VUI，`setparams` 才写全三元组）`[测]` | 旧 spike 脚本硬编码主机绝对路径与工作目录；逐帧 PIL 绘制 1080×1920 约 30 fps 渲染 240 帧 ≈ 8.2 s；纯静态卡片活跃度极低（5.1%） |
| HyperFrames | github.com/heygen-com/hyperframes，npm `hyperframes`；仓内多处版本引用并存：media-use 基线 0.8.222、MotionClone 交接 0.8.33、创作指引 0.10.46 `[厂]` | **0.10.75**（`Toolchains/hyperframes/0.10.75`，`node hyperframes.mjs --version` = 0.10.75）`[测]`；Node v26.15.0、Chrome 160.0.8195.44 `[测]` | `node <cli> render <dir> --output … --fps 30 --workers 2 --frames-cache-dir off`（需要 `HYPERFRAMES_BROWSER_PATH`）`[测]`；本轮 `engine_render.py --engine hyperframes` | `[厂]` 根节点 `data-composition-id/-width/-height/-duration`；`window.__timelines["<id>"]` 注册暂停的 GSAP 时间线；无 `repeat:-1`/无种子随机；本地 `@font-face`；先 `check` 再 `render`。`[社]` 教程（lookbk.dev 2026-12-24，0.8.192；cnbugs.com 2026-12-15，0.10.45）多为旧版本命令。 | 版本碎片化（4 个不同 pin）；生产导入合同锁 0.8.222，与 0.10.75 不一致；需 Chrome 路径；240 帧 ≈ 28 s；本轮输出 BT.709 完整 |
| Remotion | github.com/remotion-dev/remotion；锁 `runtime/remotion.lock.json` = 4.0.551（2026-12-21 release；npm 最新 4.0.553）`[厂]`；许可：个人/≤3 人组织免费，卖衍生品不允许 `[厂]` | 仓库 `extensions/animation-remotion/node_modules` **缺失**（`animation_render.py --preflight --backend remotion` → `RUNTIME_MISSING`）`[测]`；`Toolchains/remotion/4.0.551` 有 remotion + @remotion/cli 4.0.551（probe available=true）`[测]` | `python scripts/animation_render.py <project> --render --backend remotion …`；上游 `npx remotion render` | `[厂]` 动画一律用 `useCurrentFrame()` + `interpolate()`（CSS 动画不渲染）；`<Sequence>`/`<TransitionSeries>`；`staticFile()` + `<Video>/<Audio>`；显式传 composition ID | 官方 skill 不建议 `--browser-executable`，本仓适配器却传 Chrome + `--gl angle`（张力待验）；license 限制；本轮未实渲 |
| Manim Community | github.com/ManimCommunity/manim；锁 0.22.1；MIT `[厂]`；锁记录隔离 venv 路径 `…/2026-11-17/_tmp/manim-venv` | 该 venv **不存在**；`manim_render.py --preflight` → `BLOCKED / MANIM_VENV_MISSING` `[测]` | `python scripts/manim_render.py <project> --render …`；上游 `python -m manim render` | `[厂]` Scene/construct + Create/Write/Transform；`.animate`；`-ql` 迭代 `-qh` 导出；ValueTracker + always_redraw | 锁的 venv 已丢；仓内明确不用 MathTex（Windows 提权下挂起）；公式/几何专用，不适合通用流程图 |
| Motion Canvas | github.com/motion-canvas/motion-canvas；锁 3.17.2（npm latest 3.17.2）`[厂]` | `extensions/motion-canvas` 无 node_modules；`--probe` → `EDITOR_EXPORT_REQUIRED`，无无头 CLI `[测]` | 编辑器导出 MP4，再由 `scripts/motion_canvas_adapter.py` 导入 | `[厂]` `makeProject` + `makeScene2D` 生成器、`createRef`、`all/chain/waitFor`、`waitUntil` 时间事件；由编辑器 Video Settings 导出 | 无无头导出；无人值守不可用；手工导出增加复现成本 |
| Huashu Art Motion | github.com/alchaincyf/huashu-art-motion；要求 1.2.0 `[厂]`（上游已到 1.3.2） | 共享 skill store 有 1.2.0；适配器 `scripts/huashu_motion_adapter.py` `[测]` | `huashu_motion_adapter.py <project> --render --mode … --spec …` | `[厂]` 镜头表 → lint → 逐镜 → qa.py → deliver.py；单主题/调色板；单段参数化 ≤8s；反幻灯片闸门。`[社]` zhooke 博客（2026-12-03） | 历史实测：退出码 1（favicon 404）；模板默认配色与深底前景对比 1.30:1（换 #F1F5F9 后 17.22:1）`[测·上一轮]` |
| Huashu Motion | github.com/alchaincyf/huashu-motion；锁 0.3.1 / commit `52467f9`（上游 0.6.1）`[厂]` | `Toolchains/huashu-motion/0.3.1` 存在（版本与 commit 吻合）`[测]`；适配器需 `CONTENTOPS_HUASHU_MOTION_RUNTIME` 手动授权 | `scripts/huashu_motion_backend.py <project> --film …`；上游 `om` CLI | `[厂]` 单 `index.html` + 暂停 GSAP 时间线（`window.__timelines`）；`data-om-id`；`om check/still/sound/render/qa`；只做 transform 动画。`[社]` 掘金帖（2026-10-22，v0.1.1） | 自动入口需手动授权与环境变量；本轮未实渲 |

（原始逐条来源链接、访问日期与「未打开」标注见本机 `.scratch/spikes/round1-research/engines-*.md`。）

## 4. 基准与参考拆解（Task A，只读）

- **基准**：缺失（H1）。**临时对照** v4.2 `x-superplay-future-intelligence-fifo-v4.2-evidence-2026-12-30.mp4`，SHA-256 `d30ff8091c0e599d450daf5c166f01c756bbcba3f2282b403404092c429fdb67`，30.40s / 912 帧 / 1080×1920 / 30fps。本轮复测：活跃帧 **27.8%**（42/151，5fps、90×160 灰度、MAD≥0.35）、平均 MAD 0.555、最长近静止 **1.6s（22.2–23.8）**、无大幅跳切、−19.4 LUFS；`video_eval` verdict `PARTIAL`。
- **v4.2 时码要点**（1fps 抽帧 + 切点前后帧复核）：00:02 02 进入等待区；00:09.6–09.9 第一次交接；00:12 对照复位；00:16 第二次交接；17.0→17.2s 切到复算图表（上一轮 17.18s 确认）；00:21 到达线；00:24–29 只有字幕变化。问题：0–16s 卡片形状不变、标题 30s 固定、360px 下字幕约 16px 偏小、17.1s 整屏替换、无片尾出口。
- **1024 候选 v5-evidence**（1024 侧临时对照）：42.63s / 1279 帧，SHA-256 `d67be034…`；活跃 **34.4%**、平均 MAD 0.783、最长近静止 **4.4s（29.8–34.2，即「读数的边界」段）**、2 次大幅跳切（15.0s、34.8s）；`video_eval` `FAIL`（时长 42.6<45s，静止>2.5s）。
- **抖音参考（只读，不进成片）**
  - 「AI趋势报」`…GitHub神级项目一键复刻顶级UI…`（ID 7647863360217713946，67.245s，SHA-256 `04244005…`）：活跃 **74.0%**、平均 MAD 8.60、最长近静止 2.2s、48 次大幅跳切。时码：00:00–04 反例卡片 + 大花字逐秒叠加；00:04–07 透视推近真实 GitHub 页；00:06–10 双页并排比较；00:12–23 完整视图与局部放大来回切；00:24–34 真实落地页演示；00:35–44 第二个仓库；00:45–57 交互演示；00:57–01:03 夹带 Tom&Jerry（版权素材，不可迁移）。
  - 「小白debug」`…大模型推理引擎vLLM 是什么…`（ID 7698986937880743211，787.735s，SHA-256 `b83f1c3e…`，本轮只分析前 90s）：前 90s 活跃 **65.1%**、平均 MAD 5.42、最长近静止 1.8s。时码：00:09–14 真实 `transformers` 代码；00:14–19 手机↔服务器请求闭环（同一画面、元素不变状态推进）；00:20–23 GPU 队列 + 跳秒时钟；00:24–27 「+1 GPU」被划掉；00:28–39 分层图 → vLLM 插入；00:47–54 真实 `vllm serve` 终端与 OpenAI API；00:59–01:03 KV cache/PagedAttention/调度器/worker 四组件。
- **可迁移做法**：每秒都有状态变化；真实代码/命令/日志入画；先给反例再给方案；同尺度对照（同一到达线/固定观察对象）；片尾出口。**不可迁移**：参考片的画面、音频、角色、标识、第三方影视片段。

## 5. 同题对拍（8 秒代表段，两账号 × 两引擎）

变量控制：两份 shot spec 各自固定同一旁白（fi 取 v4.2 音轨 0–8s；1024 取 v5 `voice.wav` 0–8s）、同一字幕文本与时间码（各自源 `.zh.srt` 的前 3–4 条）、同一核心论点、同一 1080×1920/30fps 画幅、同一调色板与安全区（DNA caption_style 的 margin 120px → safe_area bottom 10%）。两条链路读的都是同一份 JSON。

| 文件（交付于 `2026-12-31/550-round1-head2head/`） | 账号 | 引擎 / 版本 | SHA-256 | 帧 / 秒 | 活跃帧 | 最长近静止 | 最近静止区间 | LUFS | VUI |
|---|---|---|---|---:|---:|---:|---|---:|---|
| `x-superplay-fi-shot8s-pillow-ffmpeg-pillow12.3.0-2026-12-31.mp4` | 未来智能 | pillow-ffmpeg / Pillow 12.3.0 | `99ca4630f88ceafd…` | 240 / 8.0 | 5.1% | 4.6s | 3.2–7.8 | −19.4 | bt709/tv 完整 |
| `x-superplay-fi-shot8s-hyperframes-0.10.75-2026-12-31.mp4` | 未来智能 | hyperframes / 0.10.75 | `661c1187556c48b8…` | 240 / 8.0 | 20.5% | 2.4s | 0.6–3.0 | −19.4 | bt709/tv 完整 |
| `x-superplay-1024-shot8s-pillow-ffmpeg-pillow12.3.0-2026-12-31.mp4` | 1024 | pillow-ffmpeg / Pillow 12.3.0 | `10a8eb4186d3a7b9…` | 240 / 8.0 | 7.7% | 3.2s | 0.0–3.2 | −21.3 | bt709/tv 完整 |
| `x-superplay-1024-shot8s-hyperframes-0.10.75-2026-12-31.mp4` | 1024 | hyperframes / 0.10.75 | `b4165afd1f9b8a03…` | 240 / 8.0 | 15.4% | 3.2s | 3.6–6.8 | −21.3 | bt709/tv 完整 |

（完整哈希、逐条 receipt、360px 联系表见交付目录 `manifest.json` 与同名 `.receipt.json`/`.contact-360.jpg`。渲染耗时：pillow-ffmpeg 8.1–8.2s，hyperframes 27.8–28.6s（240 帧，`--workers 2`）。）

**360px 先静音后带声的逐秒记录（目检 + 联系表）**

- 未来智能 · pillow-ffmpeg：0–3s 标题+「复算输出」面板入场后**整屏无变化**（只有顶部进度轨与 10px 游标移动）；3–7.8s 仅字幕与两根条形缓慢生长，**中部约 40% 空白**；条形标签字号小且与条端相邻。带声后字与声基本同步（旁白原轨）。判定：像翻 PPT。
- 未来智能 · hyperframes：0–1s 面板两行依次淡入（0.5s/1.2s）；1–3s 条形生长；3–7.8s 仅游标与字幕；同样的中部空白；**条形没有标签**（本轮模板缺）。带声同步。判定：比 pillow 略「活」，仍是静态卡片。
- 1024 · pillow-ffmpeg：0–3.2s 首条字幕下几乎全静止；3.5–6.9s 与 7.1–8s 只换字幕；两条数据条；「下面 0.00」条形不可见只余标签。带声同步（v5 音轨）。判定：像翻 PPT。
- 1024 · hyperframes：0–1s 面板逐行淡入；1–3.2s 条形生长；3.28–3.50s 字幕空档约 0.2s（源 SRT 句间本来就空）；其余同 pillow。带声同步。判定：同上。

**和参考/临时对照的同口径比较**

| 对象 | 活跃帧 | 最长近静止 |
|---|---:|---:|
| 本轮 4 条 8 秒样片 | 5.1%–20.5% | 2.4–4.6s |
| v4.2（临时对照，30.4s） | 27.8% | 1.6s |
| 1024 v5-evidence（候选，42.6s） | 34.4% | 4.4s |
| AI趋势报（参考，67.2s） | 74.0% | 2.2s |
| 小白debug（参考，前 90s） | 65.1% | 1.8s |

结论：两个引擎的样片都没有接近任何参考；HyperFrames 的活跃度是 pillow 的 2–4 倍，但差距主要来自「动画条目」（条形生长/行淡入），不是「状态推进」。**可迁移的下一步不是换引擎，而是让 shot spec 支持对象状态（同一队列位置、同一到达线的状态变化）与真实素材/操作证据**——这正是 H2/H4 要 Round 2 用完整片验证的。

## 6. 测试与门禁

**按新契约更新/改名的断言（均在 `tests/test_m5_motion_integration.py`）**

| 旧断言 | 新断言（为什么） |
|---|---|
| `test_an_ad_hoc_motion_backend_that_disagrees_with_dna_is_refused`（期望 `MOTION_DNA_CONFLICT`） | `test_explicit_motion_backend_is_not_refused_or_overridden_by_dna`：显式引擎写入 project.yaml 成功；未注册名报 `ENGINE_UNKNOWN` |
| `test_a_hand_written_huashu_backend_must_match_dna`（期望 `_dna_has` 报错） | `test_a_hand_written_engine_is_not_refused_by_account_dna`：`_dna_has` 通过，解析结果 `huashu-motion`、来源 `project_config` |
| `test_single_motion_backend_resolver_resolves_explicit_none_once` 中「去掉显式决定后 DNA 选择」 | 改为断言 `effective_backend=None`、`source="unset"` |
| `test_runtime_readiness_and_preflight_share_effective_backend_before_spend`（依赖 DNA 默认） | project.yaml 显式 `motion.backend: huashu-art-motion`，其余断言不变 |
| `test_runtime_readiness_checks_the_effective_motion_backend`（依赖 DNA 默认产生 Huashu 运行时问题） | 显式引擎触发 Huashu 探测；新增 unset 分支：不探测、不报 Huashu 问题 |
| `test_dna_motion_profile_fallback_and_pipeline_guard`（期望 DNA 选 huashu-art-motion） | `test_account_dna_motion_profile_no_longer_selects_an_engine`：`dna_motion_recorded` 有值、`effective_backend=None`；M4 管线 DNA 记录为 None |
| `test_stage_motion_requires_a_valid_preflight_receipt`、`test_m5_auto_selects_future_profile_motion_after_measured_narration`（fixture 仅 account_slug） | fixture 增加显式 `motion: backend: huashu-art-motion`（stage 现在不再从 DNA 取默认引擎） |

新增 `tests/test_engine_registry.py`（9 项）：注册表内置引擎与全部 probe 为数据；未知名 `ENGINE_UNKNOWN` 而非 DNA 冲突；DNA 只记录不选择、显式优先、`none` 优先；`register_engine` 扩展后可选可退；`config/engines/*.json` 声明可加载；shot spec 校验（空 shot_id、duration、headline、caption 越界、palette、主机路径）；pillow-ffmpeg 真渲 18 帧并核对统一 receipt 字段与 SHA-256；无 HyperFrames 运行时返回 BLOCKED + `RUNTIME_MISSING` 且不替换；镜级选择接受任意已注册引擎。已加进 `config/ci/test-suites.json`（`--verify-coverage` 报 212/212）。

**本轮跑过的测试（均通过）**

| 套件 | 结果 |
|---|---|
| `python tests/test_m5_motion_integration.py` | All 112 passed |
| `python tests/test_animation_backend.py` | 47/47 ok |
| `python tests/test_m5_authored_motion_boundary.py` | 7/7 |
| `python tests/test_narration_policy_and_pauses.py` | 12/12 |
| `python tests/test_account_dna.py` | 45 passed, 2 skipped |
| `python tests/test_m5_evidence.py` | 73/73 |
| `python tests/test_production_gates.py` | 72 passed |
| `python tests/test_bgm_library.py` | 34 passed |
| `python tests/test_engine_registry.py`（新） | 9/9 |
| `python scripts/dev_check.py`（提交前） | ALL CHECKS PASSED 12/12 |

**验证命令（复跑）**

```
python tests/test_engine_registry.py
python tests/test_m5_motion_integration.py
python scripts/engine_render.py --list --json
python scripts/engine_render.py --engine pillow-ffmpeg --spec <shot.json> --out-dir <dir> --json
python scripts/engine_render.py --engine hyperframes --spec <shot.json> --out-dir <dir> --json   # 需 CONTENTOPS_HYPERFRAMES_CLI / CONTENTOPS_HYPERFRAMES_BROWSER / CONTENTOPS_GSAP_FILE / CONTENTOPS_FONT_FILE
python scripts/video_eval.py <sample.mp4> --account <slug> --json
```

## 7. NOT_RUN 清单

- 创始人认可的基准片身份（H1）；上表所有「待用户拍板」项。
- 任一引擎的**完整候选**（两账号 ≥45s 成片）——本轮只做了 8 秒代表段。
- Easel v0.3.0 / v0.2.1 实渲：本机无冻结 runtime，`resolve_easel --offline` = BLOCKED；`--bootstrap` 未执行（需授权安装）。
- Remotion / Manim / Motion Canvas / Huashu Art Motion / Huashu Motion 本轮**实渲**（只有 probe/预检；Remotion 仅探到 toolchain 目录）。
- HyperFrames 生产导入（`hyperframes_import.py` 锁 0.8.222 与实渲 0.10.75 不同）；`assemble_easel.py` / M5 端到端消费。
- 有声整片主观听审、真机平台 UI/安全区、逐帧字幕可见性。
- 具名 human review；付费 provider；跨引擎混剪。

## 8. 交接（Round 2 接手点）

1. **拍板项（阻塞后续，不阻塞已完成的解耦）**：① 基准片文件/SHA；② 是否授权在隔离环境补装 Easel runtime / 在仓库 `extensions/animation-remotion` 安装锁定依赖；③ 两账号真实工程题材与素材授权；④ 是否按结论切换生产合成（ADR-023）。
2. **Round 2 第一件事：改 shot spec，不是换引擎**。新增「状态模型」字段（如 `state_events`：对象 id、位置/标签/数值随时间变化）与真实素材引用（1024 真实录屏/终端截帧；未来智能真实代码/输出），让同一画布在同一对象上推进；再用本轮两个引擎复跑同一 spec，检验 H2/H4。
3. 完整候选（≥45s）在两账号各至少 1 个引擎出片，并保留第二引擎同 spec 对拍；建议优先 `hyperframes`（本轮唯一在 2 个账号上跑通且动效最顺）与 `pillow-ffmpeg`（零依赖基线）做对比，再决定是否启用 Remotion/Easel。
4. `m5_motion_stage` 已能把 shot-spec 引擎逐镜分派到 `scripts/engine_render.py`，但缺端到端测试（用真项目跑 stage → engine_render → motion-stage.json）；Round 2 补。
5. 文档 freshness：`docs/CURRENT-STATE.md`（+zh）、`docs/PRD-ANIMATION-SKILLS-INTEGRATION.md`（+en）、`docs/PRD-RECORDING-TO-PLATFORM.md`（+en）、`docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md` 已随本提交更新到 2026-12-31。
6. 既有未提交差异（`config/media/video-eval-rubric.json`、`src/contentops/media/video_eval.py`，上一轮遗留的阈值回退）继续**留在工作树未提交**，本轮未触碰。

## 9. 再触发复核（Round 1 提示词在 2027-01-01 复跑）

- **触发情况**：Orca 自动化再次以「Round 1 · Claude Code · opus-5 · effort max」触发本分支。此时分支已在 Round 15 收尾之后（`bdba92db` → `49691619`），同一 worktree 另有多个历史轮次的再触发复核会话并发提交（Round 3 终审、5/6/8/11/13/14 复核、审计与文档日期对齐等）。本轮**没有新增或修改生产代码/测试/配置**，只对 Round 1 的 A–E 交付在当前 head 重跑验证并记录差异。复核期间 head 由 `49691619` 前移到 `08336e1f`/`d54d31fc`（均为其它会话提交），本轮未触碰其它会话的文件。
- **复核用 head**：开始 `49691619`；4 条样片在 00:15–00:24 由当时工作树产出；复核窗口内并发提交（`49691619..6dba5263`）0 条触及 shot-spec 渲染链路（`scripts/engine_render.py`、`src/contentops/media/shot_engine.py`、`src/contentops/media/engine_registry.py`）；测试与门禁结果见 §9.3。

### 9.1 A 基准与对照（H1 状态更新）

- Round 1 当轮（01:57）H1 记为「缺失证据」，用 v4.2 作临时对照。**Round 9 已更新**：用户以弹窗指认 `2026-12-30/550-fifo-review` 目录为 H1 基准证据源，主基准选同目录 `x-superplay-future-intelligence-fifo-v3-audio-first.mp4`（SHA-256 `5adaf10bd5a20bc7c6cffd049e4c783e684fc3771f4c2ab217017d37b24700a5`，25.400 s / 762 帧）；`v1-sapi`、`v2-timeline`、`01.mp4`、`02.mp4` 为同目录较早版本或对照片段。
- 本轮只读复核（2027-01-01）：该目录 5 条 MP4 存在，v3-audio-first 的 SHA-256 与 `2026-12-31-FINAL-DELIVERY.md` §1.1 一致；临时对照 v4.2 仍为 `d30ff8091c0e599d450daf5c166f01c756bbcba3f2282b403404092c429fdb67`（非基准）；两条抖音参考仍在只读参考库且 SHA 一致（AI趋势报 `042440052e9b…`、小白debug `b83f1c3e70d8…`）。三者均未入库、未进成片。
- 带时间戳拆解沿用 Round 1 §4、Round 9 §1.3 与 FINAL-DELIVERY §1（本轮未重做）。

### 9.2 B 解耦在当前 head 复核（H3/H5/H7）

代码只读核对（head `49691619` 起）：

| 检查 | 结果 |
|---|---|
| `config/accounts/x-superplay-1024.json` / `x-superplay-future-intelligence.json` 的 `visual.motion.motion_profile` | 无 `backend` 键（仅 grammars/palette/recommended_variant/style_variants/scene_templates/direction/rules） |
| `motion_backend.resolve_motion_backend` | 优先级 `explicit none > project backend > intent backend > unset`；DNA 只写入 `dna_motion_recorded`；`MOTION_DNA_CONFLICT` 在 src/scripts/config 0 命中 |
| `scripts/production_gates.py` | `MOTION_CHOICES = motion_choices()` = 注册表名字 + `none`（调用时读取） |
| `animation_backend.KNOWN_BACKENDS` | `= tuple(clip_contract_names())`（注册表 contract=clip），非硬编码名单 |
| `m5_account_dna._select_motion_backend` | 逐镜任意已注册引擎；未注册名 `ENGINE_UNKNOWN` |
| 注册表规模 | 10 个内置引擎（比 Round 1 多 `remotion-film`）；`config/engines/*.json` 外部声明与 `register_engine()` 扩展口仍在 |

**probe（`python scripts/engine_render.py --list --json`，2027-01-01 本机）**

| 引擎 | 默认环境 | 设运行时环境变量后 | 不可达原因（note） |
|---|---|---|---|
| pillow-ffmpeg | available，Pillow 12.3.0 | 同左 | — |
| easel | available，0.3.0（本 worktree `.runtime/easel-v030` 存在） | 同左 | — |
| ffmpeg（compose） | available | 同左 | — |
| hyperframes | 不可用 | **available，0.10.75** | 默认缺 `CONTENTOPS_HYPERFRAMES_CLI`/GSAP/字体等 |
| remotion / remotion-film | 不可用 | **available，^4.0.551** | 默认缺 `CONTENTOPS_REMOTION_ROOT` |
| manim | 不可用 | **available，0.22.1** | 默认缺 `CONTENTOPS_MANIM_PYTHON` |
| huashu-art-motion | 不可用（version 读到 1.3.2） | 不可用 | 适配器要求 1.2.0，共享 store 现为 1.3.2 |
| huashu-motion | 不可用 | 不可用 | 仅经文档化的手动 film 授权运行 |
| motion-canvas | 不可用 | 不可用 | 无无头 CLI，需编辑器导出 |

**同一 shot spec 不改代码换引擎（重跑，4 条全部 EXECUTED）**

命令形式（两次渲染唯一差别是 `--engine`）：

```
python scripts/engine_render.py --engine <pillow-ffmpeg|hyperframes> --spec <8s shot spec json> --out-dir <dir> --output <name> --json
python scripts/engine_render.py --compose --clips <pure.mp4> --audio <8s wav> --out <final.mp4> --json
```

样本在 `<OUTPUT_ROOT>/2026-12-31/550-round1-head2head/retrigger-2027-01-01/`（`manifest.json` 含 SHA-256、帧数、时长、分辨率、帧率）：

| 文件 | 账号 | 引擎 / 版本 | SHA-256 | 帧 / 秒 | 活跃帧 | 最长近静止 | 区间 | LUFS / TP | verdict |
|---|---|---|---|---:|---:|---:|---|---:|---|
| `x-superplay-fi-shot8s-pillow-ffmpeg-pillow12.3.0-2027-01-01.mp4` | 未来智能 | pillow-ffmpeg / Pillow 12.3.0 | `cb4784a58488647f005d3215f78b5cad285b2beaddd9f02ca85fd78cf6473ac6` | 240 / 8.0 | 15.4% | 2.8 s | 0.2–3.0 | −19.4 / −1.5 | FAIL |
| `x-superplay-fi-shot8s-hyperframes-0.10.75-2027-01-01.mp4` | 未来智能 | hyperframes / 0.10.75 | `0b93de6044e9dd96785b1d68a58509d4cbbde513f9c9a66778737fe736693d9e` | 240 / 8.0 | 18.0% | 2.6 s | 0.4–3.0 | −19.4 / −1.5 | FAIL |
| `x-superplay-1024-shot8s-pillow-ffmpeg-pillow12.3.0-2027-01-01.mp4` | 1024 | pillow-ffmpeg / Pillow 12.3.0 | `c217766053583781a62c8b95985ea0d71100b52512cb4024d3df3f153c585e56` | 240 / 8.0 | 7.7% | 3.2 s | 0.0–3.2 | −21.3 / −2.6 | FAIL |
| `x-superplay-1024-shot8s-hyperframes-0.10.75-2027-01-01.mp4` | 1024 | hyperframes / 0.10.75 | `6819200e206c719830171277194b2f5d46ca9775d8893243067f796147e6b1fd` | 240 / 8.0 | 12.8% | 3.2 s | 3.6–6.8 | −21.3 / −2.6 | FAIL |

四条均为 1080×1920 / 30 fps / 240 帧 / 8.0 s / h264 yuv420p / BT.709 三元组 + tv 限幅 / AAC 48 kHz 单声道。

**与 Round 1 当轮样本的差异**：SHA 全部不同。原因是 Round 1 之后 shot engine 改过（Round 3 证据绑定与排版、Round 9 Pillow 变量字重与 `<hl>` 高亮、Round 15 安全区版式），不是本轮改的。指标变化：FI pillow 活跃 5.1%→15.4%、最长近静止 4.6→2.8 s；FI HF 20.5%→18.0%、2.4→2.6 s；1024 pillow 7.7%→7.7%、3.2→3.2 s；1024 HF 15.4%→12.8%、3.2→3.2 s。结论不变：两条链路在 8 s 代表段上仍是静态卡片（`duration_range` 与 `static_hold_limit` FAIL；8 s 样本本就低于 45 s 时长下限，数值只作同口径比较）。

**一个如实记录的发现（spec 漂移，不是解耦失败）**：Round 1 交付的 `shot-spec-1024-8s.json` 的 `evidence_refs` 指向 `project://projects/e2e-1024-edit-evidence/sources/measurement.json`，该文件在当前 head 已改名 `sources/frame-pixel-measurement.json`（Round 3 证据绑定），直接以原 spec 渲染会 `EVIDENCE_MISSING`。本轮复跑用 scratch 副本只更新这一路径（`shot-spec-1024-8s-current.json` 随交付），交付的 Round 1 原文件未改；`shot-spec-fi-8s.json` 无需改动直接通过。

**360px 复核（1 fps 联系表 `contact-360-*.jpg`；带声主观听审本轮未做，`NOT_RUN`）**

- 未来智能 · 两引擎：0 s 条形区只有标签、1 s 起条形已长成；面板、标题、条形 1–7 s 不变；字幕 1–3 s「推理请求排在第二，要等多久？」→ 4 s「只有一个处理位。」→ 5–7 s「一号结束，二号才开始。」；画面中部约 40% 空白；字幕带在 ~86–90% 高度。
- 1024 · 两引擎：2 行标题 + 面板 + 条形；1 s 条形长成；字幕 0–3 s、4–6 s，7.0 s 落在字幕间隙（下一句 7.058 s 起）；中部空白与字幕带位置同上。
- 两个引擎在 360px 下的同秒抽帧肉眼几乎一致（版式、字号、条形、字幕位置相同）；仍是「静态卡片 + 字幕」，不是连续画布。

### 9.3 测试与门禁（当前 head）

| 命令 | 结果 |
|---|---|
| `python tests/test_engine_registry.py` | All 22 passed（Round 1 当轮 9） |
| `python tests/test_m5_motion_integration.py` | All 112 passed |
| `python scripts/dev_check.py`（第一次，head `c2930bcf` 前后） | 11/12；`governance_ledger` FAIL：并发会话 `f283834f` 把 CURRENT-STATE 头日期改到 2027-01-01，而最新 Git 快照仍 2026-12-31、`branch-registry.json` verified_at 仍 2026-12-31（3 条 issue） |
| `python scripts/dev_check.py`（第二次，head `08336e1f`） | 11/12；并发会话 `08336e1f` 已把 `governance_ledger` 修到 PASS；`doc_freshness` FAIL：`docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md` 因 `08336e1f` 触到 `config/governance/` 而 STALE（`check_doc_freshness.py` 1 stale） |
| `python scripts/dev_check.py`（第三次，head `6dba5263`） | **ALL CHECKS PASSED 12/12**（并发会话 `b43b01ce` 已复核并更新 `docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md`，`doc_freshness` 恢复 PASS；本轮只改本报告文字） |

前两次 dev_check 的失败项都来自同一 worktree 内并发会话的提交，不是本轮改动（本轮只改 `research/animation/` 文档，不改代码）；随后由并发会话自己的提交修好，第三次全绿。本轮不 bump 文档日期来消门禁。

### 9.4 与 Round 1 正文的差异（后续轮次已改写的事实）

- H1：Round 1 §0/§1「缺失证据」→ Round 9 用户指认目录，主基准 v3-audio-first（PARTIAL 结论见 FINAL-DELIVERY §5）。
- Easel v0.2.1：Round 1 列为候选、未安装 → Round 10 按用户指令退役并删除；Easel v0.3.0 本 worktree 现已有运行时（probe available）。
- Round 1 §2.4/§3 的 probe 表是 01:57 快照；Manim/Remotion/HyperFrames 运行时在 Round 6–8 配好（Toolchains 下），表内「不可用」不再代表现状。
- 引擎数 9 → 10（新增 `remotion-film`）。
- 其余：Round 2–15 的交付（三引擎完整候选、双账号成片、安全区重渲、主链 T1–T9）见 FINAL-DELIVERY §6。

### 9.5 NOT_RUN（本轮）

- 未重做引擎调研与公开实践来源（沿用 Round 1 笔记与本机 `.scratch/spikes/round1-research/`；其中来源链接不是本轮新核验）。
- 未重做基准/抖音参考的带时间戳拆解（沿用 Round 9 / FINAL-DELIVERY）。
- 未做带声主观听审、真机 UI/安全区复核、具名 human review、完整候选重渲（都保持 `NOT_RUN`）。
- 未改任何生产代码、测试、配置；未调用付费 provider；未发布；未合并 main。

### 9.6 复跑命令

```bash
python scripts/engine_render.py --list --json
# env: CONTENTOPS_HYPERFRAMES_CLI / CONTENTOPS_HYPERFRAMES_BROWSER / CONTENTOPS_GSAP_FILE / CONTENTOPS_FONT_FILE / CONTENTOPS_REMOTION_ROOT / CONTENTOPS_MANIM_PYTHON
python tests/test_engine_registry.py
python tests/test_m5_motion_integration.py
python scripts/dev_check.py
python scripts/video_eval.py <sample.mp4> --account <future-intelligence|1024> --json
```

交付（本机只读目录，不入库）：`<OUTPUT_ROOT>/2026-12-31/550-round1-head2head/retrigger-2027-01-01/`（4 条样片 + 回执 + eval + probe 列表 + 360px 联系表 + `manifest.json`）；原始复跑脚本在 gitignored `.scratch/spikes/round1-retrigger/`。
