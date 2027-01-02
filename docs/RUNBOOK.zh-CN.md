---

translation_of: docs/RUNBOOK.md
language: zh-CN
translation_status: synced
---

# 运行手册

> 最后验证：2027-01-03，分支 `feat/597-custom-scene-16x9`（Spec #596，T1 #597）：HyperFrames v2 主链解锁 `1920×1080`（16:9）画幅并接通项目内失败关闭的 `custom_scene` HTML/SVG/GSAP 注入；`scripts/check_docs.py` 与 `.verify-tmp/` 一并排除 gitignored 的 `.scratch/` 本地代理暂存区。离线验证通过（`test_video_v2_compose.py` 182/182、`test_real_source_duration.py` 25/25、离线 16:9 `hyperframes check` `state=OK` 0 findings）；30s+ 双账号真实 TTS/ASR 实跑与具名人审仍为 `NOT_RUN`。
> 最后验证：2027-01-01，分支 `feat/unified-video-master-chain`（ADR-031，Spec #582；T4 #586 / T5 #587）：唯一整片路线为统一 HyperFrames 0.10.84 v2 producer（`make_content.py check` → `make_content.py run --mode STRICT` → `video_deliver.py pack`，`src/contentops/workflow/video_production.py`）；逐行 TTS（`MiniMaxMPlanProvider`，DNA `founder_primary_v1`/`speech-2.8-hd`）或 `--narration external-audio --narration-audio <path>`，人签 `asr_policy` 词级 ASR（`receipts/asr-usage.json`），回执 `contentops.produce-video/v2` + `qc-report-<slug>.json` + `visual-gate.json` + 待签 `human-review.json` + 参考 `assets/captions/default.srt`；H3 数字人书挡退役（`AVATAR_BOOKENDS_RETIRED`）；旧 M5/Easel/V1/证据包/M4.5/demo 链路已在 #587 删除；Easel 仅保留回环工作台参考；在册套件 197。合并后复审跟进 PR #589 删除残留 M5 动效/预检模块（`m5_motion_stage.py`、`motion_backend.py`、`m5_preflight.py`、`m5_account_dna.py`、`m5_media_use_stage.py`），在任何写入前拒绝脏主工作区（`DirtyCheckoutError` / `DIRTY_MAIN_CHECKOUT`），v2 前置门对任何非空 `pronunciation` 值失败关闭 `V2_PRONUNCIATION_UNSUPPORTED`，并固定 profile `tts_model` `speech-2.8-hd` 且 `decision_refs` 含 `ADR-031`。
> 最后验证：2027-01-01，分支 `feat/video-chain-v2-consolidation`（ADR-030，Issue #579）：本机与仓库已移除 Manim、Motion Canvas、Huashu Art Motion、Huashu Motion；M5 动效仅支持 Remotion（或 `none`），M5 预检检查 `qc_visual.py` 与动效决定（不再依赖 Huashu `film_gate`），视觉门使用原生 `evaluate_visual_report`；在册套件 204。
> 最后验证：2027-01-01，分支 `feat/574-master-chain-capability`（Spec #574，ADR-029；Refs #550 #556 #561 #251）：新增 `config/media/video-master-chain.json` 与 `master_chain_profile.py`（回执绑定 `master_chain_profile_sha256`、`OFF_MAIN_CHAIN_ENGINE` 守卫、与 `hyperframes_runtime.VERSION` 及 npm `package.json` 双重销钉校验）；`hf_scene_templates.py` 新增 `formula_reveal`/`derivation`（Manim 配方语义、共享锚点不动、非重叠顺序交接），采用 HyperFrames 官方三平台交集安全区与 Pillow `getbbox`+中文 1.0em 下限量测且全模板兑现 `font_size_px`；`plan_scenes` 支持导演镜头运动（连续推近 ≤2 次）、可选 `caption_track` 词锚点（`timing_source=word-anchor`）与按镜头作用域的 `highlight_terms` 字幕高亮（并修复 W2 `visibility:hidden` 字幕不可见 bug）；`master_chain_qc.py` 实现两遍 `linear=true` loudnorm + 权威 ebur128 实测复验（`measure_audio`，−14±1 LUFS、TP ≤ −1.5 dBTP 精确上限）、`yuv420p`/BT.709/`+faststart`（`moov<mdat`）硬门，在原子晋升前的同一 staging 文件上执行前后两次全解码与时长校验；视觉节奏指标为 `source: suggested`、`hard_gate: false`，未达标记 `ADVISORY_FAIL` 且绝不置 `production_ready=true`。 本机零付费 15.1s 五类镜头真实渲染冒烟通过（`hyperframes check` `state=OK`、七域 0 error；ebur128 −19.9→−14.0 LUFS、TP −1.8 dBTP；`moov=32<mdat=17140`；SHA 匹配；抽帧证实字幕可见），详见 `research/v2-master-chain-capability-smoke-2027-01-01.md` 与 ADR-029。legacy M5/`make_content.py run` 切流已由 ADR-031 取代并在 #587 删除；30s+ 双账号正式实跑与人审仍为 `NOT_RUN`。
> 最后验证：2026-12-31，分支 `feat/video-chain-v2-consolidation`（基线 `main` @ `f229bd4b`）：记录 ADR-026/027/028 —— HyperFrames 0.10.84 是唯一整片渲染线（`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`；Remotion 模板只作组件源码，不执行 `remotion render`；Easel 退出渲染，仅保留为原生回环工作台 `scripts/easel_workbench.py`）；MiniMax 订阅 `asr-1.0` 配具名人工签批策略（`scripts/asr_authorize.py`、`asr_policy.py`）取代无条件 `ONLINE_ASR_BLOCKED`，`produce-video` 改走 `make_content.py run --mode STRICT`；质量标准按账号 DNA/题材配置纠偏并新增 `contentops.media.aigc_disclosure` 声明清单；旧渲染入口已删除（`render_film.py`、`animation_preview.py`、`build_motion_film.py`、代码动画样片驱动/打包/拆分、`huashu_motion.py` CLI 与 `media/huashu_motion.py`）；`config/ci/test-suites.json` 在册套件 207/207。仅离线验证：30 秒以上真实账号实跑、实机渲染、平台交付与外发仍为 `NOT_RUN`。新增条目：`render_video_v2.py`（HyperFrames v2 主链）、`asr_authorize.py`（MiniMax ASR 具名人工签批策略）、`easel_workbench.py`（原生回环工作台启动器）；`render_film.py`、`build_motion_film.py`、`animation_preview.py` 已退场。
> 最后验证：2026-12-30 — `X-SuperPlay-Strategy` 并入 `strategy/`（PR #553）后，`scripts/check_platform_status_sync.py` 默认将 `--strategy-root` 指向 `<repo-root>/strategy`；下文记录只读 OSS 能力/诊断命令与 Phase 2 默认关闭边界（PR #566）。
> 最后验证：2027-01-01 — `X-SuperPlay-Strategy` 并入 `strategy/`（PR #553）后，`scripts/check_platform_status_sync.py` 默认将 `--strategy-root` 指向 `<repo-root>/strategy`；下文记录只读 OSS 能力/诊断命令与 Phase 2 默认关闭边界（PR #566）。

[English](RUNBOOK.md) | [简体中文](RUNBOOK.zh-CN.md)

**按需读动效指引：** `python scripts/skill_route.py --authoring hyperframes --stage timeline` 读[时间轴创作指引](MOTION-AUTHORING-HYPERFRAMES.md)，或 `python scripts/skill_route.py --authoring remotion --stage react-clip` 读 [React 片段指引](MOTION-AUTHORING-REMOTION.md)。`--no-authoring` 不读取；`GUIDE_READ` 不代表宿主已自动发现、运行或取得授权。以下仍为 `NOT_RUN`：真实宿主技能发现、两台真实宿主各自消费的产物、视觉复核。

> 真实可执行命令。从实际脚本行为推导，非假设。

## 当前操作边界（精简汇总）

以下现行规则承接原先堆叠的验证记录；下文编号小节仍是权威命令。

- **打包与环境。** `pyproject.toml` 与 `requirements.txt` 声明核心依赖（Pillow、PyYAML、`pyJianYingDraft==0.3.1`、pytest；可选轨道 extras 见 `pyproject.toml`）。`doctor.py` 检查 Python、Node、FFmpeg/ffprobe、git、Easel 检出、仓库布局、Python 包、轨道就绪与凭据文件是否存在（仅检查存在性）。Windows 上运行 `powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1`（§0–§1）。
- **动效预检（已退役）。** 原 M5 producer 门面已在 #587 删除（ADR-031），残留 M5 动效/预检辅助（`motion_backend.py`、`m5_preflight.py`、`m5_motion_stage.py`）在合并后复审跟进 PR #589 删除；`receipts/m5-preflight.json` 与 `stage_motion` 均已退役。退役渲染器（Huashu/Manim/Motion Canvas）会被拒绝；`animation_render.py` + `extensions/animation-remotion` 仅保留为隔离的离线片段生成器，并拒绝写入 `final/`。
- **创作桥接（Draft #423）。** 在新路由视频项目中，通过 `script/lines.json` 的 `visual_shots` 与 `script/asset-map.json` 按 shot ID 指定已登记的本地文件，并保留全部语义 cue 与按顺序排定的镜头。显式 A/B 计划声明 roll、用途、`SOURCE` 与 `evidence_need`，或声明带 `motion_asset_id` 的 `ANIMATE` 解释动效；proof 必须关联当前 cue 的事实/来源与真实实物——生成图或已知库存素材永远不是 proof。未实现的源内剪裁、原声混入及未接通完整选材权利链的库存素材继续阻断。不仅校验作者指定的素材，还校验实际分镜的素材，包括原始录屏及已知同字节/路径别名。转换后修改导演计划或双语字幕会让投影过期（即使转换回执缺失）：在新受审运行中重新转换，绝不覆盖旧审批。原始刷新不能改写明确作者镜头或字幕；`ANIMATE` 不得重命名其静图来源或挂载静图。缺指定衍生文件是停止条件，不是创建或覆盖的权限；先准备并审核实际衍生文件。若所有镜头都使用已登记的作者素材，可选既有显式 `motion=none` 模式；传统自动渲染器只处理未分型的镜头。改名或移动的预览素材靠回执与摘要保持已知来源：正式分发须有现有具名权利记录，携带当前 `asset_sha256`、`distribution_authorized: true`，并在 `rights.review_evidence_sha256` 中写入该审核文件的精确摘要。这些检查不获取权利、不调用供应商，也不验证平台生产。
- **字幕与可读性权威。** 旧双语 sidecar 回执须按统一实测字幕与可读性权威重新生成，不能当作现行材料；用 `make_content.py check --visual-advice` 审阅实际素材。
- **音频、权利与意图。** 既有音频未开放为新的公共 provider，仍需实际的本人/来源/声音审核。官方 HyperFrames 遥测 opt-out 已固定，但这不代表网络隔离。记录的 no/no 开场/结尾决定与任何显式 provider、片段或肯定数字人标志冲突；有效决定与当前 intent 字节共同绑定缓存，越界 intent 路径在读取前拒绝。旧的无 intent 诊断语义不变。ASR 外发/成本授权（#441）、合成项目锁/崩溃恢复（#442）与运营者 BGM 曲库（#438）命令共存；创作指引元数据记录许可证/成本/回退与所加载指引的 SHA-256。
- **H3 数字人书挡与发音。** H3 数字人书挡已从整片链退役：任何非 `no` 的 `avatar_intro`/`avatar_outro` 都以 `AVATAR_BOOKENDS_RETIRED` 失败关闭，原 `scripts/avatar_confirm.py` 回执流程已在 #587 删除（ADR-031）。`src/contentops/workflow/m5_pronunciation.py` 保留为共享辅助（`digest`/`text_digest`/`plan`），但逐句 `pronunciation` 覆盖未接入统一 v2 链：任何声明非空 `pronunciation` 值的脚本都会在 v2 前置门失败关闭 `V2_PRONUNCIATION_UNSUPPORTED`（旧 M5 `require_review` 的 `HUMAN_LISTENING` 路径已随 M5 旁白阶段删除）。
- **视觉证据建议。** 按需运行 `python scripts/make_content.py check --project <dir> --visual-advice` 是只读的，不审批也不渲染，建议阻断时返回 4，`production_gates_ok` 保留原预检结果。在 `script/script.json` 的每个已审 `visual_shots` 条目（无此字段则用 `lines`）上声明 `evidence_need` = `direct_observation` 或 `explanation`，并填写已登记的 `candidate_asset_ids` 或作者指定的 `motion_asset_id` / `asset_id`。Git 行为可选当前截图，机制可选示意图；显式选择不合要求则阻断而非切换，未声明用途的镜头保留原行为，建议不授予使用权。统一 v2 链执行时，同时声明用途和素材 ID 的拍点会在配音前核对；分镜必须保留该精确素材及其当前本地证据/权利；明确指定但尚未生成的解释性动效在分镜时核验。本地报告只比对已登记文件、指纹与权利记录，不能从像素认定画面内容或授予发布权。完好的仅预览权文件显示 `VISUAL_LOCAL_PREVIEW_ONLY`，不是改类型冒充授权的提示。不审批、不渲染、不改文件。
- **图文物证。** 声明 `visual_evidence_required` 的当前 brief 执行逐图 role/origin/ALT/AIGC/权利/位置契约，把图片与权利文档字节绑定进文案审核与回执（`visual_binding`）；交付前须有已绑定回执，未绑定的本地回执进入 `RECONCILE_DELIVERY`，不会升级。Studio 预览检查兼容 Windows 换行。真实平台交付仍为 `NOT_RUN`。
- **QC 与字幕证据。** 技术 QC 回执绑定实测视频 SHA-256：字节未变才保持有效，同路径替换或旧版仅路径回执视为过期，可变输入或 QC 进程失败不能把旧 PASS 升级，对当前字节重新执行 QC 可恢复有效性（assembler 原子化是独立任务 #319）。合成中断时复用上次完整输出，不信任残缺文件；同名视频与 `graded_video_sha256` 不一致（或回执早于该字段）时先对当前文件重跑 QC 再继续。没有 `receipts/narration.json` 的历史或非 M5 分镜保持 `voice_not_silence` 信号通过并标注 `PROVENANCE_UNVERIFIED`；回执存在但损坏、缺失来源或 SHA 不匹配仍失败关闭。统一 v2 链把字幕保留在原生 HyperFrames captions 轨（`hyperframes_captions_track/v1`），并写出参考 sidecar `assets/captions/default.srt`；最终 QC 只接受同时绑定当前 MP4 精确字节、合成摘要、`caption-track.json` 摘要、cue 数量与合成 HTML 字幕轨的 captions-track 证明 sidecar。版本绑定的 Easel 烧录证据仅对历史项目有效。
- **X 交付与学习。** `--new` 支持 `--post-format text|image`（默认仍为 image）；纯文字包没有图片/ALT 步骤，图文帖仍须真实 PNG/JPEG 加 ALT。`--package` 绝不发帖，只有真人确认的 X 状态 URL 才能通过 `--mark-published` 记录。`x_deliver.py` dry-run 的 `x-article-sync.md` 是临时的，execute 拒绝无回执的孤儿源。X 学习入口为离线帖子指标 `x_learning_loop.py analyze` 与私有台账 `x_experience_ledger.py`。X 政策：适用 Strategy 规范 SOP 与已登记账号 DNA；来源指标与发布仍须人工核验。
- **ASR 边界。** 账号绑定自动产线不得在缺少 ASR 证据时继续，配置凭据也不等于获准外发旁白。
- **图文权威入口。** 权威命令是 `graphic_brief.py`、七个 `*_deliver.py` 与 `x_longform.py`；`graphic_deliver.py` 与 `platform_delivery.py dispatch` 失败即关闭，`graphic_daily.py plan` 只读。公众号入口是 `gzh_brief.py`、`gzh_deliver.py`（止步草稿，绝不群发）与 `codex_imagegen.py`（隐藏子进程）；`wechat_draft.py` 支持双凭据槽位（`WECHAT_1_*` / `WECHAT_2_*`）。另提供 `batch_deliver.py --manifest`、`creator_grill.py`、`graphic_image.py`、`scaffold` / `handoff-review` / `metrics-review` 预览/确认流程、`copy_review.py --batch`（纳入 `x` 并支持同批 co-sign）及一次性重试 `draft_attempts.py supersede`。`--account` / `--expect-account` 身份校验、`platform_delivery.py auth`、`juejin_deliver.py --reconcile-draft` 与 `gzh_workflow_run.py` / `x_longform.py --sync-draft` 转发入口见 §5.8。2026-12-24 批量改动未实机验证；真实平台登录身份与回读仍待确认。
- **开发门控与运行时安全。** `dev_check.py` 为每项检查标注 `repo` 或 `host_specific`，把宿主/环境阻塞的跳过子项打印为 SKIP（绝不算通过），支持 `--json`，干净全量运行末尾给出 passed/failed/skipped 与实际执行数。可跳过的独立套件使用 `scripts/test_harness.py`：含跳过时打印 `K passed, S skipped, 0 failed (E of N executed)`，零执行打印 `NOT_RUN`，绝不声称 `All N passed`。`check_skill_references.py` 先读工作树本地 `.agents/skills`，再读 `~/.agents/skills`，二者均只读；无任何 store 时报告 `[SKIP] host skill store scan`。`easel_engine switch` 保持 active/role 一致并拒绝别名/重叠根；`easel_host` 默认使用活动引擎树（`.runtime/easel-v030`），锁不一致或别名/重叠根时阻断；M5 预检在必需运行时缺失时于高成本阶段前阻断（仅合成夹具）。
- **平台路线。** 先 `platforms.py route` 与项目适配，再走 STRICT 制作，最后仅对目标平台运行 `video_deliver.py plan/pack`，并使用本期签审的 `script/platform-copy.json`；详见[平台矩阵第 4 节](DUAL-LINE-PLATFORM-MATRIX.md)。本地打包不是账号访问。
- **OSS 只读接口与默认关闭扩展。** `platform_matrix.py`、`dual_draft_view.py`、`diagnostic_bundle.py`、`content_breakdown.py`、`gzh_m1_readiness.py`、`easel_handoff_audit.py` 与 `extensions_status.py`（也可经 `contentops.py matrix|diagnostics|breakdown|handoff-audit|gzh-readiness|extensions|ops`）均只读，不触网、不读凭据、不写文件（§0.1）。7 个 Phase 2 扩展接口均为 `default_enabled=false`；启用须 Owner 另行明确批准，且每次使用都需限定范围、未过期的 `ExtensionApproval`；每个接口都公布风险/回滚步骤与纯标准库许可边界；设计批准绝不启用任何接口，实机动作仍为 `NOT_RUN`。

**先想观众要看见什么，再选素材。** 当同一拍点有多个提名且通过本地核查的文件，建议中的 `other_eligible_materials` 会列出其他可选 ID 和形式。讲机制时仍可优先示意图；演示操作则应指向实际录制、截图或原件，旁白进入下一步前就让结果出现。对比镜头用同一比例，不遮住任一边的关键值。要采用另一项，明确填它的 `asset_id`，不会悄悄改成推荐项。生图只解释，不作事实证明；另行核权的图库素材只说明情境。此命令不搜索、下载、生图、授权或审批。缺原件先实录或走已有权利审查与导入，不隐式启动图片供应商。花字只突出论点转折，结尾说清遇到每种情况该怎么做。[PDF/OCR对照片与证据](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/290#issuecomment-8119028911)。 只有本地预览权且文件回执完好的素材会标 VISUAL_LOCAL_PREVIEW_ONLY；不要改类型或补一个勾冒充授权。

选好镜头后，对着实际成片看[动效工作流规范](MOTION-WORKFLOW-SPEC.zh-CN.md)。逐镜提示是待核的问题，不是审片通过：观众想知道什么？说到结论时，画面上哪一处原件能证明它？手机看完能否说清反例？做竖屏时重新排原件，不裁掉关键数字；只需调监看音量时不要改已认可的语速。这条命令仍不会渲染、授予素材权利或发布。

## 0. 环境检查

```powershell
python scripts/doctor.py
```

## 0.1 只读 OSS 能力与诊断命令

以下命令全部本地、只读、离线：不触网、不读凭据、不写文件；只输出到 stdout。
`scripts/contentops.py` 提供等价的转发子命令（参数原样转发；工作目录为仓库根）：

```powershell
python scripts/platform_matrix.py --json                     # contentops.py matrix --json
python scripts/dual_draft_view.py --json                     # contentops.py ops --view dual --json
python scripts/diagnostic_bundle.py --json                   # contentops.py diagnostics --json
python scripts/content_breakdown.py --srt <file> --json      # contentops.py breakdown --srt <file> --json
python scripts/content_breakdown.py --asr-segments <file> --json
python scripts/gzh_m1_readiness.py --account x-superplay-1024 --content-version v1 --json
python scripts/easel_handoff_audit.py --json                 # contentops.py handoff-audit --json
python scripts/extensions_status.py --json                   # contentops.py extensions --json
```

`content_breakdown.py` 接受本地 SRT 文件（`--srt`）或有界、非符号链接的本地 ASR
片段 JSON（`--asr-segments`，兼容真实 `asr_local` 的 `{start_ms,end_ms}` 与旧版
`{start,end}`）；不调用在线 ASR 与 OCR（OCR 默认关闭且需显式授权）。
`gzh_m1_readiness.py` 只回答单个账号，永不授权发布或群发。
`easel_handoff_audit.py` 从 `runtime/easel-pins.json` 动态读取固定版本身份，并拒绝
`gzh-design`（AGPL）。

`extensions_status.py --json` 列出全部 7 个 Phase 2 默认关闭接口
（`readonly_mcp_write`、`auto_publish`、`multipost_bridge`、`online_scraper`、
`auto_reply`、`proxy_fingerprint`、`outbound_alerts`）及其 `risk_summary`、
`rollback_steps` 与 `license_boundary`。全部为 `default_enabled=false`。启用任一
接口都需要 Owner 另行明确批准，且每次使用仍需限定范围、未过期的
`ExtensionApproval`（`approved` 严格为 `True`；`approver`、`platform`、`account`、
`action`、`data_scope` 为非空字符串；`expires_at` 为带显式时区偏移的 ISO-8601
时间戳；platform、account、action 必须与请求完全一致）。设计批准绝不启用接口；
实机动作仍为 `NOT_RUN`。详见
[OSS 能力接口](OSS-CAPABILITY-INTERFACES.zh-CN.md)。

## 1. 引导（首次或清理后）

```powershell
powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1    # Windows
bash scripts/bootstrap.sh       # WSL/Linux
```

如 Easel 运行时缺失/损坏：

```powershell
python scripts/resolve_easel.py --bootstrap
```

获取顺序：git clone（策略 A）→ release archive（策略 B）→ BLOCKED。
bootstrap 只写入当前引擎在 pin 注册表中声明的根目录（v0.3.0：`.runtime/easel-v030`）。
若该路径与另一已声明引擎（例如 `.runtime/easel` 的 v0.2.1 回滚树）重叠，或经过
符号链接/junction 别名，则在任何移动或获取之前以 `BLOCKED` 失败关闭。
`bootstrap.ps1` / `bootstrap.sh` 在完成工具链与锁文件检查后转交给
`resolve_easel.py --bootstrap` 并透传其退出码，因此两个入口共享同一保护。

## 2. 验证 Easel 运行时

```powershell
python scripts/verify_easel_runtime.py --resolve-tag
```

当前生产引擎是注册表事实：`python scripts/easel_engine.py show` 应显示 `active: v0.3.0`，`v0.2.1` 为回滚树；`python scripts/easel_engine.py verify v0.3.0` 应返回 `VERIFIED` 并写入 `runtime/easel-runtime-v0.3.0.json`。

切换到另一引擎：`python scripts/easel_engine.py switch <engine> --dry-run` 仅报告，去掉 `--dry-run` 才写入。`switch` 在写入前验证目标，并同时把目标引擎设为 `production`、原生产引擎降为 `rollback`，保持 `active` 与 `role` 一致，随后重写 `runtime/easel-pins.json`、重新派生 `runtime/easel.lock.json` 并追加 `runtime/easel-engine-switch.json`。若目标未安装、验证失败，或其安装根目录经过符号链接/junction 别名、解析到仓库外，或与另一已声明引擎根目录（含 `.runtime/easel`）重叠，则拒绝且不做任何改动。

### 本地字幕字号（原适配器已退役）

原 `python scripts/assemble_easel.py <project> --workbench-runtime --sub-size 42` 字幕字号开关已随 Easel 适配器在 #587 删除（ADR-031）。统一 v2 链的字幕样式来自账号 DNA `caption_style` / `motion_profile.palette` 与 HyperFrames 字幕模板（18 字换行、官方安全区）。实际按目标尺寸看最长那句及原画底部文字，字号本身不能保证可读或不遮挡。

## 3. 创建新项目

```powershell
python scripts\new_project.py --slug my-video --title "My Video Title"
```

## 3.1 写文案前的预研门禁（必做）

在 `script/master.md` 或 `02_draft/draft.md` 出现之前，每期内容都必须有一份
经具名签字的预研包。契约 `contentops.precopy-research/v1`，详见
[PRECOPY-RESEARCH.md](PRECOPY-RESEARCH.md)。

```powershell
python scripts\preresearch.py init --project projects\my-video
python scripts\preresearch.py intent --project projects\my-video
# 通读项目、核实权威信源，填好四份文字产物
python scripts\preresearch.py check --project projects\my-video
python scripts\preresearch.py approve --project projects\my-video `
  --reviewer "你的名字" --opinion "已看过 diff 并核对来源" --confirm
```

被挡时 `check` 返回 4。`approve` 必须带具名审核人、书面理由与 `--confirm`，
没有 `--force`。签字后改动任一研究产物，回执即变为 `STALE`。这是
`production_gates.py` 中 VIDEO 的第 8 门、GRAPHIC_TEXT 的第 6 门；
`copy_review.py --approve` 在缺少它时会拒绝记录文案决策。直接预览渲染
（`scripts/render_video_v2.py --preview`）只写入 `work/`，不属正式生产；原
`m5_production.py` / `produce_video.py` 脚本已在 #587 删除（ADR-031）。

### 运营者 BGM 曲库（视频）

视频生产可以沿用现有 `make_content.py` 门禁链路使用运营者的 BGM 曲库。仓库内登记的目录是
`config/media/bgm-library.json`，只记录五首曲目，不保存音频字节：

| 曲目 id | 标题 |
|---|---|
| `the-king` | The king |
| `winning-game` | Winning game |
| `among-the-stars` | Among the stars |
| `lifetime` | Lifetime |
| `coming-days` | Coming days |

把下载好的音频放到 `assert/bgm/`（或用 `CONTENTOPS_BGM_LIBRARY` 指定目录）。文件名按曲目 id
或标题匹配，忽略大小写和标点，所以 `The king.mp3`、`the-king.wav`、`The King.m4a` 都匹配
`the-king`；每首曲目只保留一个音频文件。每首曲目还需要同目录的审核记录
`<id>.rights.json`，沿用现有的 `contentops.media-rights-review/v1` 结构，例如：

```json
{
  "schema": "contentops.media-rights-review/v1",
  "license_id": "OWNED-BY-OPERATOR",
  "source_url": "OWNED",
  "reviewed_by": "Your Name",
  "reviewed_at": "2026-12-26",
  "attribution": "The king — Your Name",
  "synthetic": false,
  "audio_sha256": "<被审音频字节的 sha256>"
}
```

`audio_sha256` 必须等于当前音频文件，使用现有的
`contentops.media.fingerprint.sha256_file` 计算（例如在 `sys.path` 含 `src` 时运行
`python -c "import sys; sys.path.insert(0, 'src'); from contentops.media.fingerprint import sha256_file; print(sha256_file(r'assert/bgm/The king.mp3'))"`）。
共享的 `contentops.media-rights-review/v1` 结构本身没有素材摘要字段，因此曲库要求此字段；
缺失或对应不同字节时失败关闭，替换音频不能复用旧审核。把摘要提升进共享 sidecar 契约是单独的
owner/schema 决策。`license_id` 必须被 `src/contentops/media/rights_gate.py` 的媒体权利策略支持（例如
`Pixabay-Content-License` 这类第三方许可必须给出真实的 `https://` 来源链接）。目录本身
不会放行权利；缺失、被拒绝或未绑定当前字节的记录保持 `RIGHTS_PENDING`。

```powershell
# 逐首报告：文件是否存在、权利状态与原因。只读，不下载。
python scripts\bgm_library.py status

# 记录视频项目的 BGM 决策，然后照常 check / run。
python scripts\make_content.py answer --project projects\my-video `
  --account explorer --asset-policy supplement --avatar-intro no --avatar-outro no `
  --narration minimax-clone --motion none --bgm library --bgm-track lifetime `
  --reviewer "Your Name" --opinion "BGM library track selected"
python scripts\make_content.py check --project projects\my-video
python scripts\make_content.py run --project projects\my-video --mode STRICT

# 或者记录项目内的一个显式本地 BGM 文件（local-asset 答案要求
# runtime_readiness 所需的 media-use 运行时锁）。
$env:CONTENTOPS_MEDIA_USE_RUNTIME_LOCK = "<本机已验证的锁>"
python scripts\make_content.py answer --project projects\my-video `
  --account explorer --asset-policy supplement --avatar-intro no --avatar-outro no `
  --narration minimax-clone --motion none --bgm local-asset `
  --bgm-audio assets\bgm\bed.wav `
  --reviewer "Your Name" --opinion "Local BGM file selected"
```

`--bgm-track` 可省略：默认 `auto` 会按项目 id 在可用曲目里做确定性轮换，同一项目重跑保持同一首，
不同项目轮换使用曲库。`answer` 会在 `project.yaml` 写入 `bgm_library` 块（`enabled: true`、
`track: ...`）。重新 answer 会刷新该块的曲目；改为 `--bgm none` 或 `--bgm local-asset` 会把已有块
重写为 `enabled: false`，避免手动或 media-use 运行继续沿用旧曲库曲目。交互式 BGM 提示保持原有默认值
`none`。

`--bgm-audio <path>` 只能与 `--bgm local-asset` 一起使用（用于 `none`/`library` 时报
`BGM_AUDIO_UNEXPECTED`），且该方案必须提供路径（缺失时报 `BGM_AUDIO_REQUIRED`）。路径以
`bgm_audio` 记录在 `receipts/production-intent.json` 中（项目相对路径，约定为
`assets/bgm/<name>.<ext>`）；`answer` 只记录，不检查也不虚构文件。

门禁报告与官方 `run` 入口共用同一个失败关闭解析器 `production_gates.resolve_bgm`：

- `bgm=none` 解析为不加 BGM；若 `project.yaml` 的 `bgm_library` 块仍为 `enabled: true` 则失败关闭（退出码 4）。
- `bgm=library` 重新读取 `bgm_library` 块，加载 `config/media/bgm-library.json`，解析本地曲库根目录
  （`CONTENTOPS_BGM_LIBRARY` 或 `assert/bgm`），并选出一首可用曲目（显式 `track` id；`auto` 按项目 id
  做确定性轮换）。配置块缺失或未启用、曲目未知或不可用时以曲库自身的错误码失败关闭
  （`BGM_LIBRARY_*`、`BGM_TRACK_*`、`BGM_NO_USABLE_TRACK`）。
- `bgm=local-asset` 先拒绝仍启用的 `bgm_library` 块，要求 `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK`
  指向一个存在的文件（`BGM_RUNTIME_LOCK_REQUIRED`），要求已记录的 `bgm_audio`（`BGM_AUDIO_REQUIRED`），
  并要求它是位于项目内、实际存在且后缀受支持的项目相对路径（`BGM_AUDIO_INVALID`）。

`runtime_readiness` 会在任何 producer 调用前报告这些失败（退出码 4）。`make_content.py run` 会复核记录的
`bgm_policy` / `bgm_track` / `bgm_audio` 在预检后未被改动（`BGM_CHOICE_STALE`），按同一规则解析，并把解析出的
文件以 `bgm_audio` 传给统一 v2 producer（`minimax-clone` 与 `external-audio` 旁白均适用）；`none` 答案不传
`bgm_audio` 参数。只要混入了 BGM，运行回执 `receipts/make-content.json` 就会写入一段不含宿主绝对路径的
`bgm` 记录（policy、source、track id/title、selection、`sha256`、记录的相对名或文件名、展示用曲库根）。

合成阶段 `build_composition` 把该文件复制到 `work/v2-composition/assets/`，并以 `<audio id="bgm-audio">`
放入单一 HyperFrames v2 时间线，使用确定性闪避时间表（`base_volume 0.2`、`duck_volume 0.08`、0.8 秒淡出）；
最终混音响度由主链两遍 loudnorm + ebur128 复验（−14±1 LUFS、TP ≤ −1.5 dBTP）把守。曲库不能与 `media_use`
的 BGM 请求或其它 BGM 素材同时启用；它不会下载、调用 Provider、花费或批准发布。本地曲库音频与
`<id>.rights.json` sidecar 在 `assert/bgm/` 与 `projects/*/assets/bgm/` 下覆盖所有支持后缀并保持忽略。
原 `stage_bgm_library` / `stage_bgm_library_mix` 两个 M5 生产者阶段及其钉死的 Easel 混音路径已在 #587
删除（ADR-031），不再写出任何 M5 BGM 回执。

## 4. 运行生产流水线

### H3 数字人书挡已退役（视频）

H3 数字人书挡不再是整片链的一环（ADR-031）。`make_content.py answer` / `check` 要求 `--avatar-intro no --avatar-outro no`；任何 `yes` 都以 `AVATAR_BOOKENDS_RETIRED` 失败关闭。原 `scripts/avatar_confirm.py` 命令、`receipts/avatar-confirmation.json` 流程与 `produce_video.py` 诊断 CLI 已在 #587 删除。H3 Provider 能力仅保留供独立使用，不是主链阶段。

### HyperFrames v2 主链、ASR 策略与原生工作台（ADR-026/027/028）

```powershell
# HyperFrames v2 主链：不调用 Easel 渲染，不烧录 ASS/SRT。
python scripts\render_video_v2.py --project projects\my-video --slug my-video --workers 2 --quality draft

# 签署项目 MiniMax ASR 外发策略（具名人工，必须带到期时间）。
python scripts\asr_authorize.py --project projects\my-video --reviewer "Your Name" --expires-at 2027-01-31T00:00:00Z --confirm
python scripts\asr_authorize.py --project projects\my-video --check

# 原生 Easel 工作台仅限回环地址（工作台角色，不是渲染器）。
python scripts\easel_workbench.py status
python scripts\easel_workbench.py serve --port 7864 --runtime auto
```

`render_video_v2.py` 写出 `receipts/render-v2-cli.json`，并保持
`production_ready: false` / `publish_authorized: false`。受治理入口
`make_content.py run --mode STRICT` 与直接 CLI `render_video_v2.py` 调用同一个
producer `src/contentops/workflow/video_production.py`，写出
`receipts/produce-video.json`（`contentops.produce-video/v2`）、
`qc-report-<slug>.json`、`visual-gate.json`、待签 `human-review.json` 与参考
sidecar `assets/captions/default.srt`（字幕仍是原生 `hyperframes_captions_track/v1`）。`asr_authorize.py --check`
离线复核策略，到期时间始终与当前 UTC 时间比较。工作台只绑定 `127.0.0.1`/`localhost`。
`render_film.py`、`build_motion_film.py` 与 `animation_preview.py` 已随旧渲染入口退场。

主链能力销钉与交付 QC（ADR-029）：链路加载 `config/media/video-master-chain.json`
（HyperFrames `0.10.84` 同时对照 `hyperframes_runtime.VERSION` 与 npm `package.json` 校验），
回执记录 `master_chain_profile_sha256`，运行中途改动 profile 会阻止晋升。候选片先写到
`final/.staged-<pid>.mp4`，在**同一 staging 文件**上完成两遍 `loudnorm` 重编码、ebur128
`measure_audio` 复验（`−14±1 LUFS`、精确 `TP ≤ −1.5 dBTP`）、`yuv420p` + BT.709 三参、
`moov < mdat`（`+faststart`）以及前后全解码与时长校验后，才原子 `os.replace` 进
`final/<slug>.mp4`。`visual_qc` 阈值为 `suggested`（`hard_gate: false`），未达标写
`ADVISORY_FAIL` 而不把 `production_ready` 置 true。任一失败保留旧 `final/` 字节与旧
`compose-v2.json`，并写 `receipts/compose-v2-qc-failed.json`。2027-01-01 已做本机零付费机制冒烟
（`research/v2-master-chain-capability-smoke-2027-01-01.md`）；30s+ 双账号正式验收仍 `NOT_RUN`。

## 5. QC

```powershell
python scripts\qc_video.py projects\my-video
```

## 5.1 统一 HyperFrames v2 主链（ADR-031）

原 V1（`run_v1.py`）、M5 证据优先链（`m5_production.py` / `produce_video.py`）与 Easel 适配器（`assemble_easel.py`）已在 #587 删除。唯一整片路径是：

```powershell
python scripts\make_content.py check --project projects\my-video
python scripts\make_content.py run --project projects\my-video --mode STRICT
python scripts\render_video_v2.py --project projects\my-video --preview   # 仅诊断：只写 work/，绝不写 final/
```

producer `src/contentops/workflow/video_production.py` 执行发布前门禁、逐行订阅 TTS（`MiniMaxMPlanProvider`，DNA 音色/模型）或显式 `--narration external-audio --narration-audio <path>`、人签 `asr_policy` 授权的词级 ASR（`receipts/asr-usage.json`）、单条 HyperFrames 0.10.84 时间线、对精确 staging 字节的 master-chain QC、项目锁内的 `final/<slug>.mp4` 原子晋升、规范 `qc_video`（`qc-report-<slug>.json`）、原生视觉 QC（`visual-gate.json`）、待签 `human-review.json` 与统一回执 `receipts/produce-video.json`（`contentops.produce-video/v2`）。它还写出参考 sidecar `assets/captions/default.srt`；成片字幕仍是原生 HyperFrames captions 轨。

H3 数字人书挡已退役（`AVATAR_BOOKENDS_RETIRED`）。`src/contentops/workflow/m5_pronunciation.py` 是保留的共享辅助（`digest`/`text_digest`/`plan`），但 v2 未接入逐句发音覆盖：任何非空 `pronunciation` 值的脚本都会在 v2 前置门失败关闭 `V2_PRONUNCIATION_UNSUPPORTED`；不再有 `--check-pronunciation` producer CLI。producer 在任何写入（含 preview）前通过 `ensure_writable_checkout` 拒绝脏主工作区（`DirtyCheckoutError` / `DIRTY_MAIN_CHECKOUT`）。本地用户素材预览使用 `render_video_v2.py --assets-dir <dir>`；导入素材保持 `USER_PROVIDED_LOCAL` / `LOCAL_PREVIEW_ONLY`，永不成为证据或分发授权。

### 统一链上的 media-use 素材（历史 M5 阶段，已退役）

原 M5 在 `projects/<slug>/project.yaml` 中的 `media_use:` 块与 `stage_media_use` 已随 `src/contentops/workflow/m5_media_use_stage.py` 在合并后复审跟进 PR #589（ADR-031）删除；统一 v2 producer 不读取 `project.yaml` 的 `media_use` 块。下方旧声明形状仅作历史参考：

~~~yaml
media_use:
  enabled: true
  mode: local-only
  requests:
    - id: support_visual
      kind: image
      intent: local support image
      rights:
        license_id: OWNED-BY-OPERATOR
        source_url: OWNED
        reviewed_by: <reviewer>
        reviewed_at: "2026-10-31"
        review_evidence: assets/support.rights.json
        attribution: project owner
        synthetic: false
~~~

单独的 `rights_reviewed: true` 会被拒绝。每个请求必须附带复核记录（`assets/<id>.rights.json`，schema `contentops.media-rights-review/v1`），其许可证、来源 URL、复核人、日期与署名必须与请求完全一致。软件许可证与非商业许可证不能用于媒体；合成素材永远不能作为证据。

```powershell
$env:CONTENTOPS_MEDIA_USE_RUNTIME_LOCK = "<本机已验证的锁>"
python scripts\make_content.py check --project projects\my-video
python scripts\make_content.py run --project projects\my-video --mode STRICT
```

统一 v2 链只接受显式输入的素材：`script/assets.json` / `sources/assets.json` 中声明权利的条目（由权利门与 `visual_route` 证据规则校验）、旁白音频（`--narration-audio`）与 BGM（由 `make_content.py run` 按记录的 `library` 曲目或 `local-asset` 文件解析为 `bgm_audio`，在单一 HyperFrames v2 时间线内混合；`render_video_v2.py --bgm <file>` 仍是不经门禁解析的直接显式文件覆盖）。media-use 素材管理仍可经 `scripts/media_use_adapter.py` 与可信运行时锁执行（`status`、`doctor`、`candidates`、`resolve`、`adopt`、`import`、`verify`）；不会调用任何供应商。运行时锁缺失或不匹配时，这些外部 media-use 调用以退出码 `4` / `BLOCKED` 停止。

## 5.2 Bundle handoff 与双线

可在 `project.yaml` 中可选地绑定 Strategy Content Bundle：

```yaml
content_bundle:
  path: bundle.json          # 相对项目目录或仓库根
  account: explorer          # explorer | thinktank
  platform: x                # 可选的交付占位
  source_map:
    SRC-20261102-001: SRC-RUNTIME-001
```

M5 会在 sources 阶段之前写 `receipts/bundle-handoff-video.json`。来源映射缺失或
不匹配会阻断运行；handoff 记录到任何阻断（例如 `PLANNED` 平台 → `PLATFORM_PLACEHOLDER`）时，
会在任何媒体生产之前以 `M5Blocked` 阻断运行，而不是生产出无法交付的媒体。

每个 handoff 都记录 Bundle 的逻辑路径、作用域与 SHA-256，两条线的构建步骤都会
重新核对：Bundle 已变更时以 `BUNDLE_CHANGED` 拒绝，未记录 Bundle 时以
`HANDOFF_UNBOUND` 拒绝。改动 Bundle 后必须重建 handoff。Bundle 必须位于项目或
仓库之内，因此从 Strategy 检出复制来的文件以相对路径记录，绝不写绝对路径。

单独生成 handoff（不生产、不发布）：

```powershell
python scripts\bundle_handoff.py projects\my-video\bundle.json `
  --account explorer --format VIDEO --project-slug my-video `
  --source-map SRC-20261102-001=SRC-RUNTIME-001 --out-project projects\my-video

python scripts\bundle_handoff.py projects\my-video\bundle.json `
  --account explorer --format GRAPHIC_TEXT --project-slug my-article `
  --platform wechat_article --out-project projects\my-article
```

## 5.3 图文人工包

图文线产出可审核的包，而不是平台草稿：

```powershell
python scripts\graphic_package.py `
  --project projects\my-article `
  --handoff projects\my-article\receipts\bundle-handoff-graphic_text.json `
  --input projects\my-article\graphic-input.json
```

写入 `receipts/graphic-package.json` 与 `receipts/graphic-preview.md`，
状态 `AWAITING_MANUAL_REVIEW`、`publish_authorized: false`。每张图都需要 ALT
与已审核权利块；缺失权利、路径逃逸或不可解码图片都会阻断。

## 5.4 受门禁保护的 Easel 宿主

仅查看状态；不启动服务、不安装依赖：

```powershell
python scripts\easel_host.py status
python scripts\easel_host.py status --verify-bytes
```

默认情况下，`status` 与 `serve` 检查 `runtime/easel-pins.json` 中活动引擎声明的运行时树
（v0.3.0 为 `.runtime/easel-v030`），绝不使用回滚树 `.runtime/easel`。若锁投影与活动引擎
不一致，或树路径经过符号链接/junction 别名、逃逸出仓库或与另一已声明引擎根目录重叠，
宿主会被阻断。

`--verify-bytes` 增加内容比对：按 git 方式对运行时树做哈希，并通过 `gh` 与锁定
提交比较。它需要网络与 `gh`；两者缺失时结果为 `HOST_BYTES_UNVERIFIED`，这不是
通过。`serve` 总是执行该比对，因此离线或已被修改的树无法启动。

在 FastAPI/uvicorn 存在且宿主安全审查记录之前，`HOST_BLOCKED` 是预期结果。
`serve` 只监听 `127.0.0.1`、拒绝所有写操作，并在到达上游前关闭 websocket
scope；**不要**直接运行上游 `easel web` 或 `web/app.py`。见 ADR-016。

## 5.5 coding agent 驱动

coding agent（Claude Code、Codex CLI、OpenCode）无需 Web 宿主即可驱动流水线：
先取计划，再执行一步，然后读取回执。

```powershell
python scripts\agent_drive.py status
python scripts\agent_drive.py plan --project projects\my-video --json
python scripts\agent_drive.py run --project projects\my-video --step produce-video --execute
```

计划固定 argv，agent 只能选步骤 id，不能给命令。`run` 不带 `--execute` 时只打印
将要执行的命令。每次执行都会写 `receipts/agent-driver-<step>.json`，包含返回码、
截断输出与 `publish_authorized: false`。

`human-review` 标注为 `authority: HUMAN_ONLY`，驱动方尝试执行会被拒绝。计划中
不存在发布、凭据或安装步骤。该驱动不需要 FastAPI、uvicorn 或运行中的宿主；
`host-status` 只是让 agent 能报告宿主状态的只读步骤。

## 5.6 Brief 文案人工审核

Brief-to-M5 桥接写入最终脚本与分镜后，先检查或记录人工文案审核，再运行 M5：

```powershell
python scripts\copy_review.py projects\my-episode --check
python scripts\copy_review.py projects\my-episode --approve `
  --reviewer "审核人姓名" --opinion "已审核最终旁白" --confirm
python scripts\copy_review.py projects\my-episode --request-changes `
  --reviewer "审核人姓名" --opinion "补充缺失的来源引用" --confirm
```

审核决定必须填写审核人、书面意见并显式传入 `--confirm`。收据绑定当前文案指纹；
修改脚本、字幕、声明、分镜或已登记资产后，旧批准会过期。该命令只记录审核决定，
不会修改文案、运行 M5 或发布内容。

## 5.7 卡片与公众号文章渲染

两个渲染器都调用固定版本 Easel Skill 并写出回执。两者都不是批准。

```powershell
python scripts\render_cards.py   projects\my-note
python scripts\render_article.py projects\my-article
```

- `render_cards.py` 把 HTML 渲染为 PNG 并跑卡片密度审计；退出码 4 表示被阻断或审计未过。
  它需要真正装好 Chromium 的 Playwright 构建：设置 `CONTENTOPS_CARD_PYTHON` 与
  `PLAYWRIGHT_BROWSERS_PATH`。
- `render_article.py` 校验文章 HTML 并包装浏览器预览；退出码 4 表示被阻断或校验未过。
  它使用 `CONTENTOPS_PYTHON` 或当前解释器，从不扫描其他解释器。
- 回执：`receipts/card-render.json`、`receipts/gzh-article.json`，两者都保持
  `production_ready: false` 与 `publish_authorized: false`。
- 两个命令都不启动宿主、不调用 agent、不访问网络。

## 5.8 交付包（视频与图文）

打包全程离线。这里没有任何一步会发布：上传器 exit 0 只记为 `UPLOADER_EXIT_0`，
只有人真正看到的 URL 才被登记为 URL。

打包之前先问清账号声明的每个平台各自要什么：计划会给出画幅、上限，以及哪些平台需要
二次成片；账号没声明的平台会被拒绝，而不是被跳过。

```powershell
python scripts\platform_adapt.py plan --project projects\my-video
python scripts\platform_adapt.py plan --project projects\my-video --platform bilibili --json
```

```powershell
python scripts\video_deliver.py plan   --project projects\my-video
python scripts\video_deliver.py pack   --project projects\my-video --thumbnails
python scripts\video_deliver.py status --project projects\my-video
python scripts\video_deliver.py record --project projects\my-video --platform douyin --url <真实URL>
python scripts\platform_delivery.py list
python scripts\graphic_brief.py --help
python scripts\gzh_deliver.py --help
python scripts\zhihu_deliver.py --help
python scripts\juejin_deliver.py --help
python scripts\toutiao_deliver.py --help
python scripts\csdn_deliver.py --help
python scripts\weibo_deliver.py --help
python scripts\x_deliver.py --help
python scripts\x_longform.py --help
python scripts\graphic_daily.py --help
python scripts\graphic_operations.py --help
python scripts\bundle_draft.py --help
python scripts\graphic_studio.py --help
```

- `video_deliver.py dispatch` 会运行外部上传器，必须同时给出 `--execute` 和运营授权（`--grant`）；
  缺任一项时它只打印将要执行的 argv。
- 图文交接用 `graphic_brief.py`，再调用一个 `scripts/*_deliver.py`。`--from-upstream` 会保存仓库内相对路径，
  因此目标目录可以与上游项目分离。批量清单必须命名为 `daily-manifest.json`，位于 `projects/_local`；
  批量审稿和交付都会消费 `graphic_daily.py plan` 的阻断结果。执行批次每次只选一个账号，且需在逐个平台核对
  当前实际登录 handle 后，为每个平台提供 `--confirm-account platform:actual_handle`；handle 必须与清单的
  `platform_account` 或该账号已登记的身份匹配。每个账号现在有独立浏览器 profile：`wcs_bridge` 与
  `wechatsync_browser.py --account <slug>` 对 1024 使用 `.runtime/wechatsync-browser-1024`，对未来智能使用
  原有的 `.runtime/wechatsync-browser`；掘金分别使用 `.runtime/juejin-browser-1024` 与 `.runtime/juejin-browser`。
  `--execute` 期间会探测当前登录账号（知乎/CSDN/头条/微博/X Articles 读取 WeChatSync 扩展「账号」页，掘金走 API 探测），
  发现会话属于其他账号时以 `ACCOUNT_IDENTITY_MISMATCH` 失败关闭、不发送草稿。回执对已探测平台记录
  `machine_verified: true` 与实际账号名；对仅由操作者确认的通道（公众号 API、X 手动）保留 `machine_verified: false`。
  平台预演模式拒绝 `--regen-cover` / `--regen-images`；先运行
  `graphic_image.py generate`，完成绑定图片摘要的人工目视验收，再运行交付且不带重新生成参数。
  非 X 原生脚本直接 `--execute` 在读取任何文件或凭证前即拒绝（`FORMAL_DRAFT_AUTHORITY_REQUIRED`），
  原生 CLI 只准备本地预演。正式非 X 草稿只从当前日清单批量入口进入：先打开真实本地预演
  （`*-delivery-receipt-preview.json` 及其成品文件），用
  `graphic_daily.py handoff-review --manifest <path> --platform <id> --account <slug> --reviewer <姓名> --confirm`
  独立具名签认该目标，再用
  `graphic_daily.py draft-confirm --manifest <path> --platform <id> --account <slug> --confirmed-by <姓名> --observed-handle <handle> --confirm`
  另行记录独立具名批确认，再运行
  `batch_deliver.py --manifest <path> --account <slug> --platforms <ids> --confirm-account platform:actual_handle --confirmed-by <姓名> --execute`。
  `--confirmed-by` / `--confirm-account` 只是必须与该预录确认相等的断言：仅在执行时提供姓名会被拒绝
  （`FORMAL_DRAFT_CONFIRMATION_REQUIRED`），确认人、观测 handle、稿件摘要或交接回执任一不符即
  `CURRENT_DRAFT_CONFIRMATION_MISMATCH`，重新签认交接会撤销旧确认。
  正式执行消费该已签预演，在同一进程范围内复核当前清单、源文、选中图片与精确标题/封面，并拒绝
  `--regen-cover` / `--regen-images`（`CURRENT_REVIEWED_ASSET_REGENERATION_REFUSED`）；成品被改动时报
  `CURRENT_REVIEWED_ARTIFACT_CHANGED`。结果为 UNKNOWN 的尝试不会被后续运行再次提交：本地尝试账本对同一
  平台 + 账号拒绝任何新尝试（`reconciliation_required`），即使受审字节已改变，直到具名人工对账
  （无草稿用 `draft_attempts.py supersede ... --confirm-no-draft`；已有草稿用 `draft_attempts.py reconcile --attempt <sha256> --reviewer <姓名> --url <url>` 或 `--store wechat --media-id <id>`）。公众号桥接尝试按受审
  `article.html` 记键，而不是每次运行都会变化的 CDN 上传 HTML。独立 `wechat_draft.py publish`、未带 `--execute` 的 `probe`
  与直接运行 `node scripts/wcs_upload_images.cjs` 均在传输前拒绝；Node 上传器只作为桥接的内部标准输入库。
  不要使用 `graphic_deliver.py --all`。
  该入口与 `platform_delivery.py dispatch` 在 Playwright 或桥接之前失败即关闭（`DEPRECATED_ENTRY_POINT`）。
  `login --then-deliver` 被拒绝。
- `graphic_daily.py plan` 只读。先用 `graphic_daily.py scaffold --manifest <path>` 预览，再加 `--confirm` 创建缺失目标；
  它保留现有文件，将共享素材复制到各目标的 `assets/shared/`。获得草稿回读或完成的人工包后，用
  `handoff-review` 签认当前稿件与回执。人工发布后由本人用 `publish_backfill.py --record` 回填真实 URL、
  公开账号与实际发布时间。指标复盘用 `metrics-review --windows-json <json> --metrics-dir <目录>`，
  数据目录与 `graphic_operations.py` 一致。错过的观测窗可明确登记为 `WINDOW_MISSED`。
  两条签认命令均在提供 `--confirm` 时写入 manifest。预演与未完成尝试分别写入
  `*-receipt-preview.json` 和 `*-receipt-attempt.json`，已验证交付回执保留独立路径。
  清单预演写入 `batch-delivery-preview.json`。`bundle_draft.py` 用于准备稿件，`graphic_studio.py` 用于检查。
- `gzh_workflow_run.py` 只是只读诊断，不是公众号交付路径。交付用 `gzh_deliver.py`。
- 公众号 attempt 卡在对账时，取完整 64 位 `attempt_sha256`；人工确认后台确实没有草稿后运行
  `draft_attempts.py supersede --store wechat --attempt <sha256> --reviewer <姓名> --reason <原因> --confirm-no-draft`，
  只授权一次重试。若已保存 draft ID，应先 verify，不得授权重投。
- X Articles 草稿入口为 `python scripts/x_deliver.py --project <dir> --id <id> --sync-article-draft --execute`。
  目标账号须已开通 Articles，并在独立桥接 profile 登录匹配账号。批量交付归入共享桥接阶段。
  短帖和 Thread 走人工包。`x_longform.py --sync-draft` 的兼容入口调用同一门禁并写同一回执。
- 用 `platform_delivery.py auth --account <slug>` 只读检查 WeChatSync 登录。桥接凭据缓存按 profile 隔离。
- 上传器与 `wechatsync` 桥接位于被 gitignore 的 `.runtime/` 树，经进程边界调用，绝不被导入。

## 5.9 公众号工作流状态

```powershell
python scripts\gzh_deliver.py --help
python scripts\gzh_runtime.py status
```

旧 `gzh_workflow_run.py` 转发至受锁验证的运行时状态查询。
公众号草稿和回读用 `gzh_deliver.py`。


## 5.10 MiniMax 付费请求状态与恢复

每个 MiniMax 计费请求都把持久租约写入机器级状态目录：Windows 为 `D:/Data/ContentOps/billing`；POSIX 为 `$XDG_STATE_HOME/contentops/billing`（默认 `~/.local/state/contentops/billing`）。`CONTENTOPS_BILLING_STATE_DIR` 可以覆盖，但同一账号的所有进程/worktree 必须使用同一个目录。请求键包含非秘密账号作用域及请求指纹的 SHA-256。OS advisory lock 只协调同一机器、同一 OS 用户；它不是跨机器或跨用户的分布式锁。不要在机器间复制状态，也不要为了重试直接删除状态文件。

进程退出会释放锁，但租约状态会保留：

- `RESERVED`：本地预留已创建，尚未进入传输层；若没有矛盾的 attempt 证据，同一请求可重新进入。
- `RUNNING`：请求可能已发送，结果未知。运行 `python scripts/paid_lease.py status --key <key>`；若 `active: yes`，说明仍有进程持锁，不得接管。孤儿状态仍保持阻断，直到恢复已有任务或基于证据对账。
- `DEFINITELY_NOT_SUBMITTED`：有正面本地证据证明本次请求未发出，或操作员用记录的证据对未知请求完成了人工对账。CLI 非零退出**不能**证明未提交。
- `AMBIGUOUS`：请求可能已到 Provider 或已计费；禁止自动重发。只有租约处于 `RUNNING` 且私有任务记录已验证时才能恢复 H3 任务；`AMBIGUOUS` 的 H3 记录只能通过 `claim`（产物已在盘上）或有证据的人工对账解除。
- `SUCCEEDED`：已记录结果摘要；原生 T2A 还绑定了 WAV 文件名和摘要。状态是机器级而产物按输出根存放，因此在另一个 worktree 写入的记录会报告“绑定文件不在本输出目录”，而不是直接复用。缺失或不匹配时阻断，不静默重生成。仅部分 Provider 支持 `--force` 作为明确的第二次付费生成。

恢复控制台（只有带 `--confirm` 的命令会修改持久租约状态）：

```powershell
python scripts\paid_lease.py list
python scripts\paid_lease.py orphans
python scripts\paid_lease.py status --key <64位十六进制请求键>
python scripts\paid_lease.py orphan --key <key> --operator <姓名> --reason "进程已退出" --confirm
python scripts\paid_lease.py claim --key <key> --artifact <已持久化音频.wav> --operator <姓名> --reason "已核验付费产物" --confirm
python scripts\paid_lease.py reconcile --key <key> --operator <姓名> --reason "查询 Provider 任务" --evidence "无匹配请求；余额快照未变化" --evidence-source "Provider 控制台，2026-12-12" --confirm
# 仅当 RUNNING 记录没有 task reference、且恢复记录无法指向可用任务时：
python scripts\paid_lease.py reconcile --key <key> --operator <姓名> --reason "任务不可恢复" --evidence "..." --evidence-source "..." --running-without-task-ref --confirm
```

`orphan` 仅在互斥锁已释放、且 RUNNING 记录没有 task reference 时，将其转为 `AMBIGUOUS`；它不会授权新的 create。活跃进程持锁时不能接管。有 task reference 的 RUNNING 必须由 Provider 集成恢复原任务（H3 会继续同一个任务，绝不创建替代任务）。`claim` 把现存文件的实际 SHA-256 绑定到 RUNNING/AMBIGUOUS 请求；操作前必须检查文件及其来源，且带 task reference 的 RUNNING 必须恢复原任务而不是被 claim。`reconcile` 必须记录操作员、理由、证据本身以及证据来源；单纯声称没有计费会被拒绝。它会把状态记为 `DEFINITELY_NOT_SUBMITTED`，但这仍是人工判断，不代表协议层 exactly-once 证明。若 Provider 无法提供可信证据，就让请求继续阻断。

Speech、Image 和 Native TTS 没有 Provider task ID 可恢复。硬杀进程可能留下 RUNNING；捕获到的 `KeyboardInterrupt` 会转为 AMBIGUOUS。Native TTS 会先持久化付费 WAV，再写 SUCCEEDED；在原子 rename 之后、写成功状态之前崩溃，可用 `claim` 恢复 `activation-raw.wav`；已有 SUCCEEDED WAV 只有在摘要匹配时才会复用。若崩溃发生在写文件与 rename 之间，会留下 `activation-raw.wav.partial`，脚本不会忽略它：确认它是完整的 RIFF/WAVE 文件后，改名为 `activation-raw.wav`，记录其 SHA-256（此时没有更早的摘要可比对），再对它执行 `paid_lease.py claim`；若是截断片段，先核对 Provider 账号再决定是否重发。恢复命令本身不会调用 Provider。H3 先写恢复标记、再写私有任务记录、最后绑定 task reference；重启后继续同一任务，命名了标记或引用的 RUNNING 记录不能用 `orphan` 丢弃；若该记录已无法指向可用任务，用 `paid_lease.py reconcile --running-without-task-ref` 并附证据解除。所有 Provider 都只保证同一请求键不会被系统自动重复 create，不声称 Provider 协议提供 exactly-once。

机器级共享仍要求同一 OS 用户及一致的 `CONTENTOPS_BILLING_STATE_DIR` 配置。不同机器或不同 OS 用户互不协调，不应并发使用同一账号/请求。

## 6. 开发门控

```bash
python scripts/dev_check.py
```

依次运行：仓库策略 → 全库密钥/路径检查 → 未跟踪项目检查 → 子进程策略 → Skill 引用 → 文档 → i18n → 文档新鲜度 → 分支台账 → 治理台账 → 冒烟测试 → 空格检查。`--quick` 只跳过仓库策略检查，其余仍运行。干净全量运行末尾会给出 passed/failed/skipped 与实际执行数，宿主/环境阻塞的跳过绝不算通过。

## 6.1 Skill 引用完整性

```bash
python scripts/check_skill_references.py
python scripts/check_skill_references.py --json
```

五个已安装的内容 Skill 引用了未合并分支上的代码。`runtime/content-skill-status.json`
记录了每一条这样的路径；当记录与当前检出不一致时检查失败：未记录的悬空引用、
已经落地（记录过时）的引用，或标记为已合并却缺少代码的 Skill。没有共享 Skill 库
的主机（CI）会跳过引用扫描，只运行“记录与分支”的一致性检查。

这里失败意味着记录需要更新——当某一层落地后，也意味着该能力现在可以在
`runtime/skill-registry.json` 中声明。

## 6.9 成片与人工发布

交付层**不自动发布**。成片在 `final/` 下：统一 v2 链（`make_content.py run --mode STRICT` 或 `render_video_v2.py`）写 `final/<slug>.mp4`，并留下 `receipts/produce-video.json`（`contentops.produce-video/v2`）、`qc-report-<slug>.json`、`visual-gate.json`、待签 `human-review.json` 与 `assets/captions/default.srt`。原 V1 `final/easel.mp4` / `final/fallback.mp4` 已退役（#587）。`video_deliver.py pack` 只选严格生产记录中明确指定的成片，要求当前 QC 的目标和
SHA-256 与该文件一致，不按名称寻找备份。缺片、同名替换、QC 不符或旧包均需重新
核对。可以先离线打包供本人审阅，但 handoff 前必须在已有 human-review.json 记录
绑定当前 video_target / video_sha256 的具名决定；只认路径的旧审核须复审。模糊补边的
横版只供诊断，不能替代需要独立审核的横版成片。未审稿件只用 plan --diagnostic-video
<文件名.mp4> 做只读检查，不生成衍生文件或进入交付。人工上传后执行
`python scripts\video_deliver.py record --project projects\my-video --platform <id> --url <真实URL>`
登记；工具退出码不是发布，URL 才是。

## 6.10 X 日常运营

`scripts/x_daily.py` 在同一套 X 把关之上回答“今天状态如何、下一件事是什么”，从不发布，也不调用 X API。

```bash
# 当日状态：额度、草稿判定、声称已发布但无 URL 的行、到期的 T+24H/T+72H/T+7D 窗口，以及唯一的下一步动作。
python scripts/x_daily.py status --project projects/x-growth-en

# 给单条记录评级；把 READY 的记录打成人工粘贴/上传包。
python scripts/x_daily.py review --id 20261030-001
python scripts/x_daily.py package --id 20261030-001

# 真人发布后记录真实状态 URL（委托 scripts/x_post.py --mark-published；非 x.com 状态 URL 会先被拒绝）。
python scripts/x_daily.py publish --id 20261030-001 \
    --url https://x.com/<handle>/status/<digits> --reviewer <name>

# 追加一次观测快照。未观测的指标直接省略；留空必须给 --missing-reason，0 表示观测到的零。
python scripts/x_daily.py metrics --id 20261030-001 --age-window T+24H \
    --source x_analytics --impressions 1200 --likes 12
```

任意命令加 `--json` 输出完整回执。`status` 还返回 `queue` 汇总（待处理草稿、待登记发布 URL、待采指标、候选数）与 `missing_inputs`，逐条说明真正缺失的输入。`discover` 在给定 `--editorial-dir` 时组合本地选题规划器；否则离线运行按账号限定的热点路由：只生成计划并读取本地缓存，不联网，没有可用来源时如实返回空列表并附 `missing_inputs`。

同一组服务函数也供本地工作台使用：`python scripts/editorial_workspace.py --x-project projects/x-growth-en` 渲染只读的 X 日常面板（加 `--x-review-id <id>` 查看单条复核）。UI 按错误码显示服务拒绝，绝不显示虚假成功。服务层还可把草稿绑定到 `ContentIntent`（`start_topic`/`draft_post`；换主题不能复用旧审批），并返回回复草稿建议（`draft_reply`），它不会写入 `posts/` 或 `posts.csv`；账号 DNA 未声明长文格式时返回 `NOT_SUPPORTED`。

## 7. Easel 上游监控

```bash
python scripts/check_easel_upstream.py
```

## 8. i18n 一致性检查

```bash
python scripts/check_i18n.py
```

## 9. media-use 素材（可选）

需要 `~/.agents/skills/media-use` 固定版本技能与 Node ≥ 22（HyperFrames 官方 CLI 下限）。**默认不授权网络、付费供应商、跨项目复用或自动发布。** 可信运行时只证明执行了什么，不授予任何发现素材的许可证。

```powershell
python scripts\media_use_adapter.py status
python scripts\media_use_adapter.py doctor

python scripts\media_use_adapter.py candidates --type image --project projects\<slug>
python scripts\media_use_adapter.py resolve --type sfx --intent "soft transition" --project projects\<slug>

python scripts\media_use_adapter.py adopt --project projects\<slug>
python scripts\media_use_adapter.py import --type image --record-id img_001 `
  --license "CC-BY-4.0" --attribution "..." --project projects\<slug>

python scripts\media_use_adapter.py verify --project projects\<slug> --path assets\pic.png
```

退出码：`0` 完成，`2` 用法错误，`5` 被阻断／需要人工决定，`1` 意外失败。授权开关（`--allow-network`、`--allow-paid --budget`、`--allow-cross-project`、`--allowed-provider`）必须显式给出，默认关闭。

`import` 拒绝空 `--license`。media-use 记录本身没有许可证字段，因此许可证必须由人决定，不能被默认填充。

### 运行时信任（任何外部调用前必需）

必须同时具备两层，任一层都不能替代另一层：

- `runtime/media-use-runtime-baseline.json` —— 提交到仓库并由所有者批准
  （2026-10-31，仅限离线范围）。批准是记录在文件里的人为决定；它不会安装运行时。
- 本机生成的锁 —— 绝对路径、node 哈希、逐文件哈希，以及已批准基线的摘要 —— 由
  `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK` 指向，绝不提交。

干净检出的机器在生成机器锁之前仍拒绝执行。基线批准记录一旦变化，基线文件摘要也会
变化，之前生成的锁将不再匹配：任何批准变更后都要重新生成锁。不要通过手工编辑锁来
让它匹配新基线。

在一台机器上准备一次：

```powershell
# 1. 人审查证据后批准已提交的基线
python scripts\media_use_runtime.py approve --approved-by "Your Name"

# 2. 安装已批准的发布（唯一需要联网的步骤）
python scripts\media_use_runtime.py install --runtime-dir D:\Data\contentops-media-use --node D:\Toolchains\node\node.exe

# 3. 生成机器锁，并与基线比对验证
python scripts\media_use_runtime.py lock --runtime-dir D:\Data\contentops-media-use --node D:\Toolchains\node\node.exe --out D:\Data\contentops-media-use\runtime-lock.json

# 4. 通过生产适配器执行本地、离线操作
python scripts\media_use_runtime.py selfcheck --lock D:\Data\contentops-media-use\runtime-lock.json --project projects\demo
```

```powershell
$env:CONTENTOPS_MEDIA_USE_RUNTIME_LOCK = "D:\Data\contentops-media-use\runtime-lock.json"
python scripts\media_use_adapter.py status
```

`install` 使用仓库内的 `runtime/media-use-package-lock.json` 执行
`npm ci --ignore-scripts`；该文件的 SHA-256 必须等于基线的
`dependency_lock_sha256`，依赖树不同即被拒绝。

`status` 每次都会重新哈希整棵运行时树，并报告 `TRUSTED_RUNTIME`、
`RUNTIME_MISSING`、`INTEGRITY_MISMATCH`、`VERSION_MISMATCH`、
`BASELINE_MISMATCH` 或 `DEPENDENCY_UNVERIFIED` 之一。重新生成锁永远不会批准发布。
没有可信锁时，项目内本地导入仍然可用，但所有外部调用都会被拒绝。

### 升级或回退 HyperFrames

升级是显式、经过审核的变更；适配器从不自动更新。

1. 更新 `runtime/media-use-runtime-baseline.json` 中的版本、官方 SRI、依赖锁摘要与包树摘要。
2. 人工审查证据后运行 `python scripts\media_use_runtime.py approve --approved-by "<name>"`。
3. 安装到**新的**运行时目录（不要覆盖可信目录），再执行 `lock` 与 `verify`。
4. 离线运行 `selfcheck`，再运行 `tests/test_media_use_adapter.py` 与 `tests/test_media_convergence.py`。
5. 将 `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK` 指向新锁。

回退：保留旧的运行时目录与其锁，把环境变量指回旧锁，并验证它针对生成时的基线报告
`TRUSTED_RUNTIME`。绝不要手工编辑锁或逐文件哈希。

### 统一链自动获取素材（历史 M5 阶段，已退役）

原 M5 在 `projects/<slug>/project.yaml` 中声明 `media_use:` 并由统一 producer 解析的路径已随 `m5_media_use_stage.py` 在 PR #589 删除；统一 v2 producer 不读取 `media_use` 块。下方旧声明形状仅作历史参考：

```yaml
media_use:
  enabled: true
  mode: local-only
  requests:
    - {id: hero, kind: image, intent: "...", rights: {license_id: OWNED-BY-OPERATOR, source_url: OWNED, reviewed_by: me, reviewed_at: "2026-10-31", review_evidence: assets/hero.rights.json, attribution: "owner capture", synthetic: false}}
    - {id: bed, kind: bgm, intent: "...", volume: 0.18, rights: {license_id: OWNED-GENERATED-LOCAL, source_url: GENERATED, reviewed_by: me, reviewed_at: "2026-10-31", review_evidence: assets/bed.rights.json, attribution: "generated tone", synthetic: true}}
    - {id: click, kind: sfx, intent: "...", at: 6.15, volume: 0.55, rights: {license_id: Pixabay-Content-License, source_url: "https://pixabay.com/sound-effects/", reviewed_by: me, reviewed_at: "2026-10-31", review_evidence: assets/click.rights.json, attribution: "Pixabay", synthetic: false}}
```

```powershell
$env:CONTENTOPS_MEDIA_USE_RUNTIME_LOCK = "<本机已验证的锁>"
python scripts\make_content.py check --project projects\my-video
python scripts\make_content.py run --project projects\my-video --mode STRICT
```

统一 v2 链只接受显式输入的素材：`script/assets.json` / `sources/assets.json` 中声明权利的条目（由权利门与 `visual_route` 证据规则校验）、旁白音频（`--narration-audio`）与 BGM（由 `make_content.py run` 按记录的 `library` 曲目或 `local-asset` 文件解析为 `bgm_audio`，在单一 HyperFrames v2 时间线内混合；`render_video_v2.py --bgm <file>` 仍是不经门禁解析的直接显式文件覆盖）。media-use 素材管理仍可经 `scripts/media_use_adapter.py` 与可信运行时锁执行（`status`、`doctor`、`candidates`、`resolve`、`adopt`、`import`、`verify`）；不会调用任何供应商。运行时锁缺失或不匹配时，这些外部 media-use 调用以退出码 `4` / `BLOCKED` 停止。

### 隔离 Easel 演示（已移除）

原 `media_use_adapter.py demo` 子命令通过另一套已验证的 Easel 运行时合成；它已在 #587（ADR-031）随 Easel 整片适配器一起删除。media-use 素材管理命令（`status`、`doctor`、`candidates`、`resolve`、`adopt`、`import`、`verify`）仍保留。

运营策划 V1（#216）：本地需求与同行案例、建议选题评分、成本分级、原生变体、日历与系列规划；不改变研究、版权或发布门禁。详见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

#211/#208 候选分支：从现有已审核 VIDEO 文案逐字派生 GRAPHIC_TEXT，共享文案 ID、研究/文案摘要、Bundle、claim/evidence 绑定；独立素材与审核。新增六个非 X 平台离线打包入口，不创建平台草稿、升级状态或发布。X 与小红书图文排除；当前仅同仓 projects/、同 Bundle、同账号 treatment、同主题的逐字派生，已通过 PR #219 合并到 `main`（12f9065d）；#211/#208 仍开放，等待真实双格式验收。 命令：`python scripts/shared_copy.py --source projects/<video> --project projects/<graphic>`，图文输入使用 `shared-copy.md` 和相同审核标题，经原 graphic_package.py 打包；`python scripts/graphic_offline.py --project projects/<graphic> --platform wechat_article --platform zhihu`。

### 本地视频增长诊断

运行 `python scripts/editorial_diagnostics.py --help`，范围参数示例见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md)。只读已有 platform-learning CSV，输出描述性 JSON，不是批准、平台取数或发布。

使用 `python scripts/editorial_daily.py plan --day YYYY-MM-DD --minutes 90` 获得本地排产建议；`rubric` 和 `review` 子命令提供绑定草稿的人工传播质量清单。见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md)。不自动路由或批准。

使用 `python scripts/editorial_issue_signals.py search --help`，按 [EDITORIAL-OPS.md](EDITORIAL-OPS.md) 示例预览公开 Issue，再人工确认登记需求观察。不登录账号，不自动采集或发布。

视频数据覆盖诊断：`python scripts/video_metric_coverage.py --help`，只读核对已有发布索引与指标，累计/未知流量不改标自然流量，见 EDITORIAL-OPS.md。

创作实验可在 plan 时预注册 --min-primary-ratio 与 --min-quality-per-hour-ratio，复盘不得事后修改阈值；见 EDITORIAL-OPS.md。

原生文案改写试点：`python scripts/native_editorial_draft.py --help`；使用现有已核验的共享图文包，流程见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md)。审核预览不是生产输入。

同行表达手法研究：`python scripts/editorial_peer_patterns.py init`，人工标注后执行 `review`。见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md)，不自动爬取。

可选生产成本范围：`python scripts/make_content.py run --project projects/<project> --mode STRICT --lane L2 --dry-run`。见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md)。L1 仅现有图文，L1/L2 禁止额外生成素材；H3 数字人书挡在统一链上已退役（`AVATAR_BOOKENDS_RETIRED`）；L3 保留已有门禁。不保证工时或额度，不静默降级。

每日运营工作台：`python scripts/editorial_workspace.py --day YYYY-MM-DD --minutes 90`；在现有可编辑工作台显示只读排产、需求计数与延期原因，见 EDITORIAL-OPS.md。

系列排期：`python scripts/editorial_series.py schedule --help`，按 EDITORIAL-OPS.md 示例查看每周计划缺口和现有选题来源重复提示，不代表实际发布。

原生改写离线交付：native_editorial_draft.py approve 后 export（见 EDITORIAL-OPS.md）；人工复核实际预览，检查证据与素材，不发布。

本地生命周期：editorial_lifecycle.py init/status；工作台可选 --metrics-dir .local/platform-learning 展示同一视图。见 EDITORIAL-OPS.md。

### 验证最终视频字幕（#301）

M5 单旁白字幕逐行要求非空文本和有序、不重叠、位于实际旁白内的时间段。只有旧收据全部缺行 ID 且行数完全一致才按位置匹配。覆盖率是实际写出的字幕时段并集除以含停顿的旁白总时长，沿用 80% 下限；校验失败不覆盖旧字幕和收据。

最终 QC 对明确要求的字幕需解码出匹配的正文和时间，或读取同时绑定当前字幕字节（SRT 或人工编写的 ASS）与最终 MP4 字节的 Easel 烧录证据。证据可来自 M5 合成收据，或写在 MP4 旁且绑定输出路径的 sidecar；sidecar 必须指向本次评分的确切 MP4 路径。亮底带、其他字幕轨、旧收据或不匹配的 sidecar 均不能通过。编辑或拼接改变 MP4 或字幕字节后不能继承旧烧录证明；可读性、真实口播同步仍需人工核验。

### 听审当前成片旁白（#326）

技术质检离线解码成片第一条音轨，检查持续信号及常见立体声转单声道时的损失。本地筛查使用 100 毫秒窗口、−48 dBFS RMS 下限、至少三个连续窗口和不高于 15 dB 的下混损失。按 SHA 验当前旁白资产和成片，按已有行时段找源音频有效窗口；成片需保留至少 80%，不把段间有意停顿当丢字。片头偏移只取同一成片摘要绑定的既有合成收据。以上不是平台或 EBU 音量规范。

有声音不等于有正确旁白，背景音乐或音效仍可能达到能量门，不能确认读词、音画同步或真实手机播放。具名本人照既有审核流程听当前成片，检查可懂度、台词、同步和背景音比例。不调用在线 ASR 或外部服务。

缺少 `receipts/narration.json` 只说明这是历史或非 M5 分镜，不说明混音有故障。持续、单声道兼容信号通过而该收据不存在时，`voice_not_silence` 保持 `ok=true` / PASS，状态记为 `SIGNAL_OK_PROVENANCE_UNVERIFIED`、`provenance_state=PROVENANCE_UNVERIFIED`；`narration_intelligibility` 仍为 INFO `NEEDS_HUMAN`，备注说明缺少 M5 旁白收据。收据只要存在就必须可验证：JSON 损坏、schema 不符、音频资产缺失或越出项目目录、SHA-256 不匹配都按 `NARRATION_UNVERIFIED` 失败关闭（`ok=false`，要求旁白时判 FAIL）。缺少收据也不豁免静音、仅点击声或单声道相位抵消，这些情况仍使 `voice_not_silence` 失败。

### 强制重渲剪辑镜头（#311）

原 `produce_video.py --rerender-shot <placement-id>` M5 路径已在 #587（ADR-031）随 M5 producer 与 Huashu/Manim/Motion Canvas 适配器一起删除（退役引擎已在 ADR-030 卸载移除）。`scripts/animation_render.py` + `extensions/animation-remotion` 仅保留为隔离的离线 Remotion 片段生成器，并拒绝写入 `final/`；它不是主链阶段。

### 核对旁白与分镜对齐（#318）

M5 会在分镜和动效前校验有序旁白时间轴。文稿行 ID 必须唯一；时间收据只要带 ID，就必须逐行对应当前文稿顺序，不得重复、漏段、混用 ID 与位置回退。仅旧版完全不带 ID 的收据可按位置匹配，且有效时间行必须与文稿严格等长。复用本地旁白时先校验，再覆盖当前音轨和收据。

每个视觉镜头有自己的 ID，同一句可连续配多个镜头，但不跨句重排。时间有限且不超出实测音频；独立舍入允许一毫秒边界误差。句间自然停顿仍留给上一段画面，末镜头停在末段实测结束，不把音轨尾部静默伸成旁白。异常会中止，不静默排序、删段或补段。时间有效不代表已证明口播内容，也不授予渲染、平台操作或审批许可。

### 受限安全分流（#314）

| 证据 | 能证明什么 | 谁负责跟进 |
|---|---|---|
| ContentOps 仓规 CI | 该版本的仓库治理结果，不等于安全处置结案 | CI 维护者 |
| 单独获权的 Workbench 检查或托管告警 | 声明范围内存在信号，不等于确认或与 CI 等价 | 仓库安全维护者 |

在现有受限事件记录或权限受控的告警界面记录准确提交、获批准检查及其版本、范围和受限证据引用。范围或状态未证实就记 UNKNOWN。只有安全维护者明确确认同一不透明案号时，才归并，并保留受限的各项观察，不按类别、数量或措辞归并。例如 A、B 归入同一已确认案号；C 同类别但案号不同，D 尚未确认案号，均须独立保留。这只是抽象示例，不是扫描结果。

安全维护者负责分派和复验。确认夹具后的例外须经最小授权并明确复验时间，不降低阈值；确认事件按现行获权响应流程处理。公开只报聚合处置状态（夹具、受限调查、已处置、未知），不报告案号、位置、数值或原始输出。本次不扫描、不处置、不改豁免或托管设置。参考 [GitHub 告警](https://docs.github.com/zh/code-security/concepts/secret-security/about-alerts)、[GitLab 工程流程](https://docs.gitlab.com/user/application_security/secret_detection/pipeline/)和[华为云告警处置](https://support.huaweicloud.com/intl/zh-cn/usermanual-dsc/dsc_01_4394.html)。

### 显式指定交接视频方向（#324）

`video_deliver.py plan --project <项目> --variant horizontal` 要求当前已选择的版本是具名审核通过、带原生素材质检的 1920×1080 横版。本片不新增渲染器或实际 16:9 媒体：原生横版须作为独立审过的外部选择提供，其端到端渲染在本片仍未验证，也不放宽任何门禁。以实际显示尺寸和完整可解码性为准，不遍历备选文件；显式选 `--variant vertical` 同样拒绝横版。仅查看未审阅版本可用 `plan --diagnostic-video <文件.mp4> --variant horizontal`，结果标记为诊断。省略方向参数仍是原有精确选版规则；模糊填边载体仅诊断，不得代替原生版本。想换版本，先制作、质检和审核，不等同于发布授权。

计算展示方向时先把像素宽高比应用到编码尺寸，再处理旋转。显式交接在生成命令前可能重新完整解码，不把缓存包当作当前成片仍可读的证明。

### 从当前成片版本截取封面候选（#325）

用 `video_deliver.py pack --project <项目> --thumbnails` 从当前首条字幕结束时刻机械裁切三种比例的静帧候选。没有字幕时从起点取；时间超出视频轨或 FFmpeg 没输出新图时不交接旧图。历史候选保留，当前包记录来源视频摘要、请求时刻及各新图的摘要和尺寸。仅改字幕锚点也要重打包；状态和交接拒绝无匹配来源的旧包或变化过的图片。机械截图不等于设计过的封面，不代表平台已接受。

### 移动视频交接包（#323）

整体复制或移动项目。包内视频、封面、字幕来源及诊断载体使用项目相对引用，状态和交接按本次指定的项目读取，不再使用旧路径。同一已审内容字节仍可核验；文件改变、缺失或字幕／封面变更会阻断旧交接。历史绝对路径包须用 `video_deliver.py pack` 重新打包，不猜路径、不自动迁移。交接命令回执可能包含当次解析出的绝对参数，仅作历史记录，不是可重放计划。

### 核对成片的实际显示画幅（#312）

用视频流编码宽高和像素宽高比求精确显示比例，再应用旋转。探针只取主显示视频流；附着封面图与定时缩略图不作为成片测量，仅有附着图的文件直接阻断。以整数展示的像素尺寸只是说明，校验不把 3:4 四舍五入成 9:16。像素比例未声明时用标准方形像素默认值；数据无效、旋转不支持或尺寸为零会阻断。不会更改平台配置或你选的横竖方向。旧包缺画幅证据或实测不一致时重新打包。

### 跨分支打开视频项目时保留原旁白

`make_content.py check` 和 `run --dry-run` 会检查当前版本能否执行已保存的旁白选择。出现 `NARRATION_INVALID` 表示没有选择或当前版本不支持，不会自动换个声音。保留原音轨和回执，回到支持该受审录音的工作流，或由操作者明确改选。出现 `NARRATION_CHOICE_STALE` 表示预检之后选择发生变化，请重新检查。两种状态都不授权合成、外发音轨或发布。

## 10. 交付产物存储目的地

完整契约（注册表、适配器、回执、策略）见 [STORAGE-DELIVERY](STORAGE-DELIVERY.md)。

```bash
python scripts/storage_deliver.py destinations
python scripts/storage_deliver.py deliver --source projects/<slug>/06_delivery --destination local --target 2026-12-31/<slug>-delivery
python scripts/storage_deliver.py deliver --source projects/<slug>/06_delivery --destination local --target 2026-12-31/<slug>-delivery --apply --receipt .verify-tmp/storage-delivery.json
python scripts/storage_deliver.py verify --source projects/<slug>/06_delivery --destination local --target 2026-12-31/<slug>-delivery
```

目的地声明在 `config/storage/destinations.json`（默认 `local`；`feishu` 用官方 `lark-cli`；`google_drive` 用 `rclone`；`baidu` 用官方 `bdpan` CLI，限 WSL/Linux/macOS）。不加 `--apply` 不复制任何文件。覆盖需 `--approve-overwrite`；L2+ 跨境需 `--authorize-cross-border`；L3 在任何目的地都被拒绝。云端真实传输仍为 `NOT_RUN`；离线适配器测试使用注入的 runner。`video_deliver.py pack --storage-destination <id>` 提供同一可选后置步骤。
