---
translation_of: docs/TEST-PLAN.md
language: zh-CN
translation_status: synced
---

# 测试计划

[English](TEST-PLAN.md) | [简体中文](TEST-PLAN.zh-CN.md)

> 本地验证策略权威文档、套件清单与 CI 接线。
> Last verified: 2027-01-03. `tests/test_video_v2_compose.py`（`CanvasAndCustomSceneTests`，182/182）覆盖 `resolve_canvas`（`1920×1080` + `1080×1920`）、`load_custom_scene_templates` 失败关闭安全/资产路径改写及 `_render_v2_candidate` 16:9 接线（Spec #596、T1 #597）。
> Last verified: 2027-01-02. 现有 `test_video_v2_compose.py` 覆盖 FIFO 比较的常驻到达标签、分步入场的时间点和首行留屏。`test_derivation_transform_fades_out_previous_steps_and_keeps_last` 覆盖原有的步骤替换（#556）。
> 最后验证：2027-01-01，分支 `feat/unified-video-master-chain`（ADR-031，Spec #582；T5 #587；合并后复审跟进 PR #589，分支 `fix/582-final-review-20270101`）：移除被移除 M5/Easel/V1/证据包链路的 11 个测试套件 —— 8 个纯删除（`test_v1_narration_source.py`、`test_m5_asr_gate.py`、`test_m5_bundle_handoff.py`、`test_m5_asr_boundary.py`、`test_m5_media_traceability.py`、`test_m5_media_use_workflow.py`、`test_golden_variant_ab.py`、`test_avatar_opt_out_boundary.py`）加 3 个宿主套件（`test_m5_evidence.py`、`test_m5_compose_recovery.py`、`test_m5_motion_integration.py`，其保留原语用例已迁移到新套件后旧文件删除）—— 并新增 4 个套件（`tests/test_evidence_and_media_contracts.py`、`tests/test_video_transaction_and_qc.py`、`tests/test_motion_chain_contracts.py`、`tests/test_video_production.py`）；`config/ci/test-suites.json` 从 `84e08bcb` 的 **204** 个套件（13 pytest + 191 standalone）变为 **197** 个套件，与磁盘全部 `tests/test_*.py` 一一对应（13 pytest + 184 standalone），即 204 − 11 + 4 = 197。合并后复审跟进 PR #589 删除残留 M5 动效/预检模块（`m5_motion_stage.py`、`motion_backend.py`、`m5_preflight.py`、`m5_account_dna.py`、`m5_media_use_stage.py`）并只在保留套件内裁剪/改写用例，清单不变（仍为 197/197）；下方各套件计数已更新：`test_account_route.py` 14、`test_brief_to_m5.py` 19、`test_easel_runtime_safety.py` 16、`test_m5_pronunciation.py` 3。
> 最后验证：2027-01-01，分支 `feat/video-chain-v2-consolidation`（ADR-030，Issue #579）：移除 4 个退役引擎专用套件（`test_manim_integration.py`、`test_manim_extensions.py`、`test_p3_motion_canvas.py`、`test_huashu_runtime_contract.py`）；`config/ci/test-suites.json` 在册 204 个套件与磁盘 `tests/test_*.py` 一一对应；`test_animation_backend.py` 覆盖 `UNSUPPORTED_BACKEND` 失败关闭与仅 Remotion clip 契约。
> 最后验证：2027-01-01，分支 `feat/574-master-chain-capability`（Spec #574，ADR-029）：`tests/test_video_v2_compose.py` 从 31 扩展到 **70** 项测试（仍在既有 `config/ci/test-suites.json` 的 207 个 CI 注册套件内，未新增未登记套件文件）。新增覆盖：主链 profile 销钉/指纹/中途漂移二次校验、`OFF_MAIN_CHAIN_ENGINE` 守卫、`formula_reveal`/`derivation` 模板与非重叠交接、官方安全区与中文 1.0em 下限字宽且模板兑现 `font_size_px`、词锚点 `caption_track` 对齐、按镜头作用域的字幕高亮与 `opacity` 显隐回归、确定性 BGM duck 包络、loudnorm 参数与 JSON 解析、纯 Python MP4 `moov<mdat` 偏移、精确 −1.5 dBTP 上限与 `0.0` LUFS 判定、灰度/RGB 帧指标与 `NOT_RUN` 视觉 QC fail-closed，以及两条**真实 FFmpeg** 集成测试（合成片 loudnorm/容器交付，及仅注入 `hyperframes_render` 适配器与 `asr_fn` 边界的真实 `compose_project_v2` QC/晋升全链路；真实 FFmpeg 用例带显式 `skipUnless(shutil.which('ffmpeg'))`，依赖 vendor gsap 的用例沿用 `_NEEDS_VENDOR_GSAP` 显式 SKIP 由 harness 单独计数）。本机 Windows 装齐 vendor gsap 定向跑 70/70 OK；另有真实 Chrome + HyperFrames 0.10.84 冒烟实录见 `research/v2-master-chain-capability-smoke-2027-01-01.md`。
> 最后验证：2026-12-31，分支 `feat/video-chain-v2-consolidation`（基线 `main` @ `f229bd4b`）：记录 ADR-026/027/028 —— HyperFrames 0.10.84 是唯一整片渲染线（`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`；Remotion 模板只作组件源码，不执行 `remotion render`；Easel 退出渲染，仅保留为原生回环工作台 `scripts/easel_workbench.py`）；MiniMax 订阅 `asr-1.0` 配具名人工签批策略（`scripts/asr_authorize.py`、`asr_policy.py`）取代无条件 `ONLINE_ASR_BLOCKED`，`produce-video` 改走 `make_content.py run --mode STRICT`；质量标准按账号 DNA/题材配置纠偏并新增 `contentops.media.aigc_disclosure` 声明清单；旧渲染入口已删除（`render_film.py`、`animation_preview.py`、`build_motion_film.py`、代码动画样片驱动/打包/拆分、`huashu_motion.py` CLI 与 `media/huashu_motion.py`）；`config/ci/test-suites.json` 在册套件 207/207。仅离线验证：30 秒以上真实账号实跑、实机渲染、平台交付与外发仍为 `NOT_RUN`。新增套件：`test_video_v2_compose.py`（31）、`test_asr_minimax.py`（29）、`test_aigc_disclosure.py`（8）、`test_easel_workbench_cli.py`（7）、`test_hyperframes_render.py`（17）、`test_huashu_runtime_contract.py`（2）；随旧脚本删除 `test_motion_build_reliability.py` 与 `test_code_animation_consistency.py`。
> 最后验证：2027-01-01（Issue #570：新增 `tests/test_storage_delivery.py`（51 项离线检查）并注册到 `config/ci/test-suites.json`；仅离线。）
> 最后验证：2026-12-30（PR #566：新增 7 个 OSS 套件行——平台统一矩阵 15、公众号 M1 就绪 12、Easel 交接审计 7、双草稿视图 15、脱敏诊断包 8、内容拆解 11、Phase 2 扩展 12；均已作为独立脚本套件接入 CI；仅离线）。
> 最后验证：2026-12-30（PR #553 将 `tests/test_strategy_sync.py` 接入 `config/ci/test-suites.json`，含 YAML 解析版 X 账号一致性与 `strategy/` 检查；`tests/test_x_growth_contract.py` 扩展支持双主 X 账号；仅离线，远端 Actions 因账单/限额 `NOT_RUN`。）
> 最后验证：2026-12-29（PR #496 将 `tests/test_manim_extensions.py`（21 项离线检查）接入 CI；PR #497 在 `tests/test_m5_evidence.py` 新增 #255 AC1/AC2/AC5 MOV/PDF/hint/回执回归（68 项，已在本地验证）；PR #498 为唯一权威 `contentops.motion-backend/v1` 与预检回执绑定扩展 `tests/test_m5_motion_integration.py` 及相关动效夹具；仅离线。）
> 最后验证：2026-12-28（PR #491 在 `tests/test_avatar_opt_out_boundary.py` 新增 6 项边界回归测试；仅离线。）
> 最后验证：2026-12-28（PR #478 / #140-T4 门面 seam 离线核验；测试计划未变。）
> 最后验证：2026-12-28（将 `test_graphic_operations.py` 中 `_graphic_matrix` 的时钟固定为 `STAMP`，避免跨 7 天指标窗口后 CI 漂移。）
> 最后验证：2026-12-27（草稿 PR #470，Refs #463 #251）。CI 接入 `tests/test_bgm_dropout_sfx.py`（37 项离线检查）：BGM 淡出跨度与滤镜表达式、保持时长的章节转场、确定性的标准库程序化 SFX、本地 SFX 解析与 `index_audio_library`。章节转场的显式选择：80% 硬切下限适用于所有时间线，归档 #238 的短时间线例外为 `NOT_APPLIED`；`expected_output_duration_s` 是规划算术（`planner_simulation_from_declared_segment_durations`），`measured_output_duration_s` 为 `NOT_RUN`。索引消费规范 Rights Gate 处置：evidence-only 行保持 `EVIDENCE_ONLY`，规范合成的 synthetic/generated 行保持 `REJECTED_SYNTHETIC`，待审行保持 `PENDING_HUMAN_REVIEW`，只有已获媒体使用授权且非合成的行才变为 `CLEARED_LOCAL`/可用（既不带 `media_use_authorized: True` 也没有非空 `license_id` 的处置以 `PENDING_HUMAN_REVIEW` 失败关闭）；共享的 `index_local_tracks` 评估路径已用 synthetic、生成许可与 evidence-only 行锁定；无法索引的行（无路径/文件、非音频后缀、无法解析或越出根目录的路径）在 `invalid_rows`/`invalid_count` 中明确报告，不再静默丢弃。畸形或不可读的 manifest 以 `INVALID_MANIFEST` 失败关闭；共享的整份 manifest 形状校验（`bgm_tracks` 行与 `sfx` 条目）让 `index_audio_library` 与 SFX 解析（`resolve_sfx_asset_report`）对同一文件给出同一原因，且畸形 manifest 不会回落到目录或后备搜索。类型合法但不可用的 manifest `sfx` 条目（无文件、非音频后缀、越界路径、文件缺失）列入 `rejected_manifest_entries`，不再静默跳过；manifest 中的 SFX 提示名（cue）不区分大小写匹配。章节转场链以未舍入的时长计算，因此小数段长仍报告 `duration_preserved`。测试只评估规划算术；所生成淡出 `volume` 表达式与转场图的 ffmpeg 接受性、实测运行时输出时长、可听/真实渲染证据与权利批准仍为 `NOT_RUN`。
> 最后验证：2026-12-27 — 与受保护的 `main` @ `118ab6a2` 同步：CI 接入 `tests/test_m5_asr_boundary.py`（#441）、`tests/test_m5_compose_recovery.py`（#442）与 `tests/test_bgm_library.py`（#438）；BGM 共存测试夹具缩短项目名，使 #442 的 `run-<run_id>-*` 暂存目录不超出 `MAX_PATH`。仅离线合成测试；未调用服务提供方、未做真实配音/数字人渲染或平台实跑。
> 最后验证：2026-12-27（Refs #291 #367，逐句发音门禁）。CI 接入 `tests/test_m5_pronunciation.py`（7 项离线检查）：逐句 `anchor`/`reading` 规则校验且不改写旁白或字幕，试听复核绑定计划/音频/文本/逐句时间/复核人，非本地提供方与未复核/仅 ASR 音频在任何工作前被拒绝，仅复用完全匹配的当前本地已复核音频，在素材导入/预检/brief 准备/写回执/复用缓存之前拒绝，以及 `--check-pronunciation` 打印评审材料并显式给出 `real_voice_synthesis: "NOT_RUN"` 与 `real_audio_acceptance: "NOT_RUN"`。仅使用合成静音 WAV、临时项目与伪造 HUMAN_LISTENING 声明；未做合成、提供方调用、ASR 或真实试听。
> 最后验证：2026-12-27（Refs #254 #251，非交互 H3 数字人确认回执）。`tests/test_production_gates.py` 现为 65 项：`AvatarConfirmationReceiptTests` 覆盖经 `make_content.py run` 入口的有效 / 缺失 / 损坏 / 过期 / 项目错误 / 意图错误 / 提供方错误 / 配额错误回执（有效回执交给生产者，缺失时保持失败关闭的 `ask` 默认，任何无效回执在调用生产者前以其具体代码阻断），意图字节变化使已签回执失效，仓库外项目的完整路径绑定，以及签名端校验；`AvatarConfirmCliTests` 覆盖离线 `avatar_confirm.py sign/check` 退出码、篡改拒绝与 `produce_video.py --avatar-confirmation-receipt` 参数。`tests/test_m5_motion_integration.py` 现为 78 项：有效回执记录非交互 CONFIRMED 的 H3 同意并传给构建，过期、损坏或不匹配的回执在 brief 准备或构建前失败关闭。仅离线夹具；未调用提供方、未花费、未渲染或发布。
> 最后验证：2026-12-26（`feat/437-bgm-library`，Refs #437，已与 `main` @ `118ab6a2` 对齐）。`tests/test_bgm_library.py` 现为 34 项离线检查，使用合成字节覆盖五首曲目目录、本地 id/标题匹配、权利拒绝与 `audio_sha256` 绑定、确定性选择、项目导入/冲突、M5 阶段、旁白后的实测增益计算（18 dB 目标、静音/无效拒绝、真峰值钳制）、重新回答/交互门禁策略、M5 构建集成、有效节目窗口：合成校准音证明响亮的开头与短曲循环边缘在循环/截断放置下仍保持 18 dB 余量（用独立的 ffmpeg ebur128 校验，仅在缺少 ffmpeg/ffprobe 时跳过），而未知或不一致的旁白窗口会阻断，以及原生尾段共存：实测曲库增益由 #377 本地混音原样应用，闪避前精确验证解码后的原生底轨覆盖（仅在 ffmpeg 侧链压缩 EOF 时容忍至多一帧颗粒丢失且不补静音），可听原生音轨不添加 `apad`，原生底轨偏短仍失败关闭并保留已有终版，候选路径拒绝权利记录不再绑定当前字节的替换曲库音频；`tests/test_gitignore_evidence_policy.py` 为 20 项，覆盖自有曲库与项目本地输出下所有支持音频后缀及权利 sidecar。无真实音频、清权、渲染或发布，也不宣称最终混音试听验收。
> 最后验证：2026-12-27（fix/319-compose-lock-and-recovery，基于受保护的 main @ 176973ae；Issue #319）。CI 接入 `tests/test_m5_compose_recovery.py`：真实独立进程锁竞争、中断合成后回滚并保留先前终版 SHA-256 与回执、声明的后处理失败拒绝进入审核、过期 QC/人工审核不继承。仅离线合成媒体；未调用服务提供方、真实数字人、配音或平台实跑。
>

> 最后验证：2026-12-27（Issue #258 AC1–AC4，`fix/258-ci-skill-baseline`，基于 `main` @ `d631ab4e`）。`scripts/test_harness.py` 成为独立测试套件共用的诚实汇报器：跳过项单独统计并与通过项分开打印，明确给出实际执行数；只要存在跳过（或零执行/零声明），就不再打印 `All N passed`（零声明返回 1；全部跳过打印 `NOT_RUN` 并返回 0）。`scripts/dev_check.py` 将每项检查明确分类为可复现的 `repo` 或 `host_specific`，把环境阻塞/宿主扫描子项标为 SKIP 且绝不计为通过，并新增 `--json`；`scripts/test_basic.py` 已接入该汇报器。`tests/test_honest_test_reporting.py`（19 项）覆盖汇报器、`dev_check` 分类、迁移后的套件与正确的文档事实；`tests/test_skill_references.py`（20 项）覆盖工作树本地 store 优先、共享库只读、env store 标签、宿主扫描显式 SKIP 与已刷新的状态元数据。23 个可跳过的套件已迁移到共用汇报器，包括账号 DNA、合成锁/恢复、Easel bootstrap guard 与 Manim 集成。本轮只跑离线仓库检查；跨仓库的宿主全局 Skill 同步为 `NOT_RUN`。
> 最后验证：2026-12-27（PR #443 主线同步：`main` @ `d631ab4e` 已含 #441 ASR 外发/成本授权与 #442 合成锁/恢复，并保留 #424 图文视觉证据复切）。仅离线验证，真实平台交付仍为 `NOT_RUN`。
> 最后验证：2026-12-27（Issue #256 AC2–AC4 运行时安全，基于 `main` @ `84d788a5`）。`tests/test_easel_runtime_safety.py` 已接入 CI，共 19 项离线检查：引擎切换保持 `active`/`role` 一致并重新派生锁；pin 注册表拒绝不一致的角色；宿主解析活动引擎树（不再指向回滚 `.runtime/easel`），拒绝别名/重叠树与锁不一致，并针对活动树验证字节；解析器拒绝符号链接/junction 别名、逃逸及与另一已声明引擎根目录重叠；media-use 受信锁在任何启动前把 `verb_prefix` 绑定到已批准基线；M5 预检在任何高成本阶段前阻断缺少 `qc_visual.py`、Huashu 缺失/未声明版本或缺少 `film_gate.py`，或 Easel 运行时被阻断；v0.3.0 / `bb3c8ff` pin 与锁保持不变。仅合成夹具与模拟验证；未做真实渲染、引擎切换或 Provider 调用。
> 最后验证：2026-12-26（#424 复切，基于 `main` @ `176973ae`；Refs #253 #255 #295）。CI 接入 `tests/test_graphic_visual_evidence.py`（视觉证据契约、文案审核字节绑定、回执/成品版本绑定、CSDN 本地预览 CLI）与 `tests/test_graphic_adapter_visible_images.py`（可见 Markdown 选择器不把代码示例当素材）；`tests/test_graphic_studio.py` 新增 Windows 换行预览检查，`tests/test_unified_graphic_gates.py` 新增未绑定视觉回执的 `RECONCILE_DELIVERY` 门。仅离线，不登录、不投草稿、不发布。
> 最后验证：2026-12-27（424-A 正式原生草稿权威；Refs #424 #253）。CI 接入 `tests/test_batch_authority.py`（49 项离线检查）：所有原生直接 `--execute` 在读取文件/凭证前拒绝（`FORMAL_DRAFT_AUTHORITY_REQUIRED`）；仅文案审核而无具名 `LOCAL_PREVIEW` 交接不能到达传输；成品被改动报 `CURRENT_REVIEWED_ARTIFACT_CHANGED`；真实 CSDN 适配器在进程内批范围内以测试替身端到端执行（再次运行不重发）；知乎/掘金/头条/微博/公众号预览都绑定其实际成品文件；仅在执行时提供 `--confirmed-by` 而无另行预录的 `graphic_daily.py draft-confirm` 记录会被拒绝（`FORMAL_DRAFT_CONFIRMATION_REQUIRED`，确认人/handle/稿件/交接回执不符为 `CURRENT_DRAFT_CONFIRMATION_MISMATCH`，重签交接会撤销旧确认，且 `draft-confirm` 拒绝过期或非 `LOCAL_PREVIEW` 交接）；先前 UNKNOWN 的草稿尝试在共享尝试账本、公众号桥接路径（按受审 `article.html` 记键，而非每次变化的 CDN 上传 HTML）与官方 API 尝试账本上都会跨运行阻止同一平台 + 账号的新尝试（`reconciliation_required`），直到具名人工对账（跨公众号桥接/官方 API 通道切换同样拦截，且已消费仍为 UNKNOWN 的重试可按名对账（图文账本用 `draft_attempts.py reconcile ... --url`，官方账本用 `--store wechat --media-id`，CLI 输出与落盘记录一致）或再次授权；损坏的重试授权或不可读账本失败即关闭，损坏的重试授权仍追踪其已消费的重试预留，已有已报告/已登记草稿的尝试或已消费重试拒绝无草稿重试，公众号预检遵循记录在已消费重试上的对账）。`tests/test_wcs_bridge_version.py` 新增传输范围检查（无范围不启动子进程、同步前核对正文/封面/标题、拒绝 Node 上传 CLI、仅内部标准输入库），`tests/test_unified_graphic_gates.py` 通过内部运行时保留重新生成/上游复核检查。仅离线，使用测试替身传输；不登录、不投草稿、不发布。
> 最后验证：2026-12-26（`fix/421-historical-wechat-routing-20261226`，基于 `main` @ `4d6898da`；Refs #253）。`tests/test_account_route.py` 现为 13 项：历史公众号工作区保持只读，`account_slug` 保持未设置并标 `NEEDS_INPUT`，引导到 `graphic_daily.py` / `graphic_brief.py` / `gzh_deliver.py`，不再给出 vendor 命令。`tests/test_platform_registry.py` 新增 CLI 呈现检查：`wechat_article` 用当前注册模型区分 `gzh_deliver.py` 为 primary、`wechat_metrics.py` 为 support，不改变其他平台状态或条目。仅离线，不登录、不投草稿、不发布。
> 最后验证：2026-12-26（#312，PR #351）。`tests/test_video_platforms.py` 覆盖 1:1 附着封面之后仍选主显示视频流，以及仅有附着图的文件阻断；使用合成元数据夹具，保持离线。
> 最后验证：2026-12-26 — 草稿 #370 新增 S4 真实 CLI 回归，比较原门禁不变、实录与示意、作者指定冲突、仅供查证或过期素材及无写盘。
> 最后验证：2026-12-26（fix/306-qc-artifact-binding-governed，基于受保护的 main @ 2f5d5987；Issue #306）。技术 QC 回执绑定实测视频 SHA-256：字节未变才保持有效，同路径替换或旧版仅路径回执视为过期，可变输入或 QC 进程失败不能把旧 PASS 升级，重新对当前字节执行 QC 可恢复有效性。人工审核与发布门禁保持关闭；assembler 原子化留在独立任务（#319）。
> 最后验证：2026-12-26（#311 离线候选）。核对只给目标传强制标志、拒用旧缓存、失败恢复、兄弟镜头及制品摘要；FFmpeg 样本不代替 Remotion 实测。
> 最后验证：2026-12-26（`fix/300-reviewed-video-selection`，PR #334，Refs #300）。`tests/test_video_platforms.py` 离线生成并完整解码两条合成短片，覆盖改名/换序后的收据选择、失效或缺失成片、诊断变体隔离与具名人审；`tests/test_m5_bundle_handoff.py` 覆盖绑定视频字节变化时撤销旧审核。未调用上传器或平台。
> 最后验证：2026-12-26（#374 Easel 字幕字号覆盖 + #431 原子合成，基于 `main` @ `01d89150`）。`tests/test_windows_paths.py` 现为 8 项，覆盖默认/显式 `--sub-size`、作者 ASS 与渲染前拒绝，以及失败时保留原成片的暂存/解码/提升流程。
> 最后验证：2026-12-26（草稿 PR #376，Refs #294，基于 `main` @ `01d89150`）。`tests/test_windows_paths.py` 现为 10 项：在 #374/#431/#364 适配器检查之外，新增先阻断、不替换已审终版的声明循环 BGM 音轨跨度门。真合成媒体回归覆盖音轨短尾、晚起、缺音轨、AAC 微差与有意不加 BGM；字幕缺失不得掩盖该门。
> 最后验证：2026-12-26（基于 #376 的草稿 PR #377，Refs #294）。`tests/test_windows_paths.py` 现为 12 项：在 #374/#431/#364/#376 适配器检查之外，新增两项原生尾段混音检查：在已渲染的原生底轨上保留真实的晚起音乐与音效，原生底轨本身偏短时拒绝补静音并保留已审终版。只有侧链键可以加 `apad`，可听的原生音轨绝不加；输出的 `audio_mix` 回执不冒充有音乐。
> 最后验证：2026-12-26（`fix/video-current-evidence-source-bytes`，PR #365，基于 `main` @ `ce963883`）。`tests/test_production_gates.py` 新增 `VideoSourceBytesTests`（有效、过期、缺失与无法解析的视频来源字节，固定的 `sha256`/`bytes` 与实际文件漂移时报过期，摘要大小写归一化，以及 `make_content.py check` 对过期来源字节的阻断）；稳定生产门禁套件共 50 项。
> 最后验证：2026-12-26（`feat/graphic-account-isolation-image-strategy`，基于 `main` @ `bf1a62f2`）。CI 新增接入 `tests/test_account_profiles.py` 与 `tests/test_gzh_bridge_channel.py`；同步更新 image-router、platform-registry、batch-deliver、daily、operations、copy-review、GZH、掘金与平台交付套件，以覆盖账号 profile、回执落盘路径和自检路由检查。离线通过不等于平台实跑验收。
> 最后验证：2026-12-26（#320 离线 ASR 边界，基于 `main` @ `2f5d5987`）。ASR 边界测试只用合成音频、假传输、零凭据，覆盖账号绑定默认离线/人工复听阻断回执、插桩验证公开入口拒绝前不读音频/凭据/网络、假传输的允许/拒绝路径，以及未知结果须先对账；未调用真实检测服务。
> 最后验证：2026-12-26（#320 显式在线 ASR 外发/成本授权，基于 `main` @ `176973ae`）。`tests/test_m5_asr_boundary.py` 已接入 CI，共 27 项离线检查：绑定 `(audio_sha256, processor, purpose, expires_at, cost_scope)` 的有效授权允许一次假传输调用，音频字节只读取一次并核验上传载荷后记录绑定回执；缺失/过期/无时区/不匹配/超限的授权在零凭据读取、零传输调用前拒绝；持久化的 `receipts/asr-usage.json` 阻止授权重放，`DELIVERED` 对账保留已用额度，`NOT_DELIVERED` 释放预留尝试；UNKNOWN 传输结果（含非 OSError 的 `http.client`/适配器异常）记录须对账回执，并在具名对账前阻断盲目重试或验收；默认离线/人工路径保持不变。未读取真实凭据、未上传音频、未调用真实检测服务，也未完成人工复听。
> 最后验证：2026-12-24（图文闭环整改分支，基于 `main` @ `63b46a20`）。CI 新增接入 `tests/test_creator_grill.py`、`tests/test_batch_deliver.py`、`tests/test_workflow_review_links.py`、`tests/test_browser_runtime.py`、`tests/test_wcs_bridge_version.py`、`tests/test_draft_attempts_retry.py`、`tests/test_image_router.py` 与 `tests/test_unified_graphic_gates.py`。离线通过不等于平台实收。
> 最后验证：2026-12-22，`main` @ `b23c3870`。CI 点名 `tests/test_delivery_brief.py`、`tests/test_bundle_draft.py`、`tests/test_graphic_studio.py`、`tests/test_graphic_daily.py`、`tests/test_graphic_operations.py` 与 `tests/test_x_longform.py`。离线通过不是平台实收。
>
> 最后验证：2026-12-21（PR #387，`wechat_article` 切片）。新增 `tests/test_wechat_theme.py` 并接入 `.github/workflows/ci.yml`，`tests/test_wechat_draft.py` 扩充至 23 项（双账号凭据槽位、正文图 CDN 改写与回读归一化）。
> 最后验证：2026-12-20 — S4 用真实 CLI 比较原门禁，覆盖实录与示意、作者指定冲突、仅供查证或过期素材，并核对无写盘。
> 最后验证：2026-12-19——定向回归覆盖成片字节变化、旧质检、质检进程失败后残留旧 PASS、全量解码失败与原子提升失败保护旧片。路径样式测试不代替 Windows 原生执行。 视频交付 CLI 离线生成并完整解码两条合成短片，验证改名/换序仍选中收据所指版本、缺失/替换/失效停留、诊断变体隔离和具名人审；未调用上传器或平台。
> 最后验证：2026-12-17（X 本地候选）。学习回路与私有经验测试覆盖账号诊断、范围召回、同龄对照、不完整和负向反馈拒绝升级。只用合成数据，不读个人运营库。
> 最后验证：2026-12-13——`tests/test_paid_lease_hardening.py` 由 14 项增至 24 项（孤儿恢复、claim、对账证据与来源、真实子进程崩溃、已成功产物复用、带标记 RUNNING 的 CLI 出口）；`tests/test_minimax_h3.py` 为 115 项，新增“恢复后任务终态失败必须进入 AMBIGUOUS 且仍可对账”。清单计数已更新。
> 最后验证：2026-12-12（整合分支）。相对 `main` 新增两个套件，且都已接入 CI：`tests/test_x_daily.py`（15 项）与 `tests/test_paid_lease_hardening.py`（14 项）；若干既有套件扩充（H3、speech、image、native TTS、M5 evidence、M5 motion、content router、delivery gate、graphic workflow、video platforms、copy-review integrity、agent driver）。下方清单已加入这两个新套件。
> 最后验证：2026-12-11（P0 安全分支）。复核现有 H3/speech/image/native-TTS 套件中新增的 P0-07 租约测试，以及 M5 handoff 套件中的 approved Bundle 测试；未新增独立套件；其余事实未变。
> 最后验证：2026-12-09 —— 已复核本次改动的行为差异；本文其余事实未变。
> 最后验证：2026-12-08，复核 X V2.0-R1 变更（实验节奏、默认 text、短帖审核范围、状态兼容）；本文档其他事实未变。
> 最后验证：2026-11-26，#219 共享文案与离线图文入口核对；#219 已合并到 `main`（12f9065d）。
> 最后验证：2026-11-21，已核对 #205 字幕行为回归及 #206 分镜抽取对应的 CI 已注册测试套件；没有新增独立测试套件，也没有改变素材证据或人工审核边界。
> `config/ci/test-suites.json` 逐一枚举（由 `.github/workflows/ci.yml` 通过 `scripts/run_ci_tests.py --verify-coverage` 执行）。此处不写死数量，
> 以 `python scripts/run_ci_tests.py --verify-coverage` 为准（截至 2027-01-01 为 197：13 pytest + 184 standalone）。
> 最后验证：2026-11-14；已实施 X / 跨平台本地分析和人工选题回流，不代表真实平台效果或发布。
> 新增纯文字稿件 READY/发布包/真实URL记录、图文缺图拒绝、分题材评分门槛与账号合同的回归测试；CI结果以PR实际检查为准，不将测试用URL冒充真实平台发布。
> 本分支增加 X 本地数据分析测试及 CI 步骤，测试使用合成 CSV，不上传真实后台数据。
>
> 最后核验：2026-11-06，`fix/6-brief-copy-review`。

## 按风险等级进行本地验证

根据受影响的行为与风险选择检查，而不是根据改动文件数量。优先静态分析，再运行最小且直接相关的现有套件。未运行的测试**不等于**通过。没有直接适用的自动化测试时，不要仅为“有测试”而新增测试；只有明确证明覆盖不足且行为值得回归保护时，才补最小测试。

| 等级 | 范围 | 本地验证 |
|---|---|---|
| **L0 — 文档/非行为变更** | 文案、Markdown、注释、非行为性说明 | 不运行业务单元、集成或 E2E 测试。仅运行直接相关的文档/链接/一致性检查；修改双语镜像时运行 `check_i18n.py`。不运行 `doctor.py`、`qc_video.py` 或完整 `dev_check.py`。 |
| **L1 — 局部低风险代码** | 不改变公共契约的局部 Bug 修复/配置逻辑 | 优先静态分析；适用时通常最多运行一个直接相关的现有套件。若无适用套件，明确报告静态验证及尚未覆盖的运行时行为。不自动跑全量测试。 |
| **L2 — 常规功能** | 普通接口/组件、新业务逻辑、非关键媒体逻辑、Bundle/Router/工作流局部变更 | 运行相关现有测试，通常为 1–3 条针对性测试命令。跨模块契约受影响时只增加必要的契约检查，不扩展到无关模块。 |
| **L3 — 高风险** | 人工审批/执行授权；Provider 计费、额度或真实调用；媒体权利/证据；凭证/访问；CI/安全门禁/公共契约；固定 Easel 运行时/升级；数据损坏、重复扣费或错误发布 | 执行覆盖相应风险所需的单元、契约、集成及回归检查。保留 Fail-Closed 与人工审批。真实付费调用、外部写入、真实渲染或人工审核仍需单独授权。普通测试预算不能豁免必要安全检查。 |

### 本地命令按需触发

- `python scripts/doctor.py`：仅用于环境依赖、运行时、安装或部署状态变更。
- `python scripts/qc_video.py <project>`：仅用于实际视频产物或视频 QC 行为；不作为通用代码检查。
- `python scripts/test_basic.py`：仅用于相关脚本入口或基础行为。
- `python scripts/dev_check.py`：准备 PR 时运行一次完整本地门禁；不要求每次小改动后重复运行。
- `python scripts/dev_check.py --quick` **只跳过**仓库策略检查；仍运行子进程策略、skill 引用、文档、i18n、`test_basic.py` 和 `git diff --check`。它不是针对性或轻量相关测试模式。
- 仅当仓库文件放置/安全策略或 CI 套件接线受影响时运行 `python scripts/check_repo_policy.py`。

## 预算、重试与停止条件

普通开发任务的验证开销目标约占总投入 20%–30%，这是规划参考，不是安全上限。L0 不跑业务测试；L1 通常最多一条针对性测试命令；L2 通常最多三条相关测试命令；L3 根据实际风险确定。

后续改动不可能影响已通过命令时，不要重跑。失败后先诊断，只重跑受修复影响的检查，不盲目重试。没有证据表明存在覆盖缺口时，不扩展测试矩阵。若验证超出普通预算，说明其针对的具体风险。

当需求已实现、必要的直接相关验证通过、没有已知阻断缺陷且没有遗留关键风险时立即停止。测试通过后，不自主扩展测试、不做无关重构或新一轮全面审查。未运行的测试必须如实标记为未运行，不能写成通过。

## 本地开发与 PR/CI 的区别

日常本地开发采用上述 L0–L3 策略。准备 PR 时保留完整现有本地门禁（`python scripts/dev_check.py`）及相关业务回归测试。GitHub Actions 仍是完整套件权威执行环境：Ubuntu 与 Windows 测试任务，加上仓库策略检查（含 receipt-secret 检查）。不得关闭、删除、弱化或绕过 CI、必需检查、分支保护或安全门禁。局部本地测试通过不代表完整 CI 矩阵通过。

## 套件运行方式与接线

多数套件是独立脚本，以 `python tests/test_<name>.py` 运行，例如：

```bash
python tests/test_video_transaction_and_qc.py
python tests/test_media_convergence.py
```

`config/ci/test-suites.json` 枚举的 197 个 `tests/test_*.py` 套件中，有 **13** 个为 pytest 收集（`mode: "pytest"`，通过 `python -m pytest` 执行）；其余 **184** 个直接以 `python tests/test_<name>.py` 运行（`mode: "standalone"`）。`.github/workflows/ci.yml` 通过 `scripts/run_ci_tests.py --verify-coverage` 执行该清单。通过 pytest 运行的套件为：`tests/test_account_profiles.py`、`tests/test_batch_authority.py`、`tests/test_batch_deliver.py`、`tests/test_browser_runtime.py`、`tests/test_draft_attempts_retry.py`、`tests/test_graphic_adapter_visible_images.py`、`tests/test_graphic_visual_evidence.py`、`tests/test_gzh_bridge_channel.py`、`tests/test_image_router.py`、`tests/test_unified_graphic_gates.py`、`tests/test_wcs_bridge_version.py`、`tests/test_workflow_review_links.py` 与 `tests/test_x_article_sync.py`。

当前套件权威清单为 `config/ci/test-suites.json`；只有登记在该清单中且 `.github/workflows/ci.yml` 执行 `scripts/run_ci_tests.py --verify-coverage` 的套件才算接入 CI。`check_repo_policy.check_test_suites_registered_in_ci` 与 `scripts/run_ci_tests.py --verify-coverage` 会发现未接线或过期的清单条目。

## 当前清单

套件内函数数目只是下限，因为列表驱动和 unittest 风格套件定义检查的方式不同。

| 套件 | 文件 | 数量 | CI |
|---|---|---:|---|
| 交付简报契约 | `tests/test_delivery_brief.py` | 已接入 CI | 是 |
| Bundle 草案准备 | `tests/test_bundle_draft.py` | 已接入 CI | 是 |
| 图文 Studio 投影 | `tests/test_graphic_studio.py` | 已接入 CI | 是 |
| 七平台日计划 | `tests/test_graphic_daily.py` | 已接入 CI | 是 |
| 人工发布回填 | `tests/test_graphic_operations.py` | 已接入 CI | 是 |
| 正式批量草稿权威（424-A） | `tests/test_batch_authority.py` | 已接入 CI | 是 |
| X 长文兄弟记录 | `tests/test_x_longform.py` | 已接入 CI | 是 |
| 脚本冒烟 | `scripts/test_basic.py` | 12 | 是 |
| X 增长与文案 Skill 样本/草稿/指标契约 | `tests/test_x_organic_growth.py` | unittest（新增 11 项文案回归） | 是 |
| Windows 子进程 | `tests/test_windows_subprocess.py` | 47 | 是 |
| Windows 路径 | `tests/test_windows_paths.py` | 12 | 是 |
| 视频事务锁、回滚与 QC（#319/#587） | `tests/test_video_transaction_and_qc.py` | 已接入 CI | 是 |
| M2 语音 | `tests/test_minimax_speech.py` | 88 | 是 |
| M2.1 声音克隆 | `tests/test_minimax_voice_clone.py` | 41 | 是 |
| M2.2 克隆路由 | `tests/test_minimax_clone_route.py` | 23 | 是 |
| M2.2 体验金激活 | `tests/test_voucher_activation.py` | 9 | 是 |
| 现金激活恢复 | `tests/test_cash_activation_recovery.py` | 20 | 是 |
| 原生 T2A 适配器 | `tests/test_minimax_native_tts.py` | 13 | 是 |
| 主机绑定审计 | `tests/test_host_binding_audit.py` | 9 | 是 |
| M3 图片 | `tests/test_minimax_image.py` | 85 | 是 |
| M4 H3 视频 | `tests/test_minimax_h3.py` | 116 | 是 |
| M4.5 媒体收敛 | `tests/test_media_convergence.py` | 97 | 是 |
| media-use 适配器 | `tests/test_media_use_adapter.py` | 56 | 是 |
| M4.6 enhanced golden | `tests/test_enhanced_golden.py` | 18 | 是 |
| Golden 语音资产 | `tests/test_golden_voice_assets.py` | 10 | 是 |
| Golden 干净检出重建 | `tests/test_golden_voice_rebuildability.py` | 6 | 是 |
| 锁定输入可复现性 | `tests/test_locked_input_reproducibility.py` | 10 | 是 |
| 源证据 gitignore | `tests/test_gitignore_evidence_policy.py` | 20 | 是 |
| 本地审批 gitignore | `tests/test_local_approval_gitignore.py` | 5 | 是 |
| 证据与媒体契约（#587） | `tests/test_evidence_and_media_contracts.py` | 已接入 CI | 是 |
| GitHub 仓库来源适配器 | `tests/test_repo_source_adapter.py` | 3 | 是 |
| 运营者 BGM 曲库 | `tests/test_bgm_library.py` | 34 | 是 |
| BGM 淡出跨度、章节转场、音频库索引与程序化 SFX 辅助（#463） | `tests/test_bgm_dropout_sfx.py` | 37 | 是 |
| 平台注册表 | `tests/test_platform_registry.py` | 26 | 是 |
| 稳定生产门禁 | `tests/test_production_gates.py` | 65 | 是 |
| 内容路由 | `tests/test_content_router.py` | 63 | 是 |
| 热点源 | `tests/test_hotspot_sources.py` | 51 | 是 |
| 账号 DNA | `tests/test_account_dna.py` | 37 | 是 |
| 账号发现 | `tests/test_account_discovery.py` | 23 | 是 |
| 脚本草稿 | `tests/test_script_draft.py` | 20 | 是 |
| 来源质量 | `tests/test_source_quality.py` | 21 | 是 |
| 账号路线 | `tests/test_account_route.py` | 14 | 是 |
| X 有机增长与文案契约 | `tests/test_x_organic_growth.py` | unittest（47 个测试方法，含 11 项文案检查） | 是（最新 main） |
| X 本地学习闭环 | `tests/test_x_learning_loop.py` | unittest，含确认、未知和冲突账号 | 是 |
| X 私有写作经验 | `tests/test_x_experience_ledger.py` | unittest，含离线反馈和格式适用性 | 候选已接入 |
| X 讨论候选排序 | `tests/test_x_discussion_candidates.py` | 10 | 是（最新 main） |
| 跨平台本地学习闭环 | `tests/test_platform_learning_loop.py` | 12 | 是（最新 main） |
| Brief → M5 桥 | `tests/test_brief_to_m5.py` | 19 | 是 |
| 真实素材时长门 | `tests/test_real_source_duration.py` | 17 | 是 |
| 卡片渲染器 | `tests/test_render_cards.py` | 19 | 是 |
| 公众号文章渲染器 | `tests/test_render_articles.py` | 36 | 是 |
| 公众号运行时适配器 | `tests/test_gzh_runtime.py` | 13 | 是 |
| ASR 传输（SiliconFlow） | `tests/test_asr_siliconflow.py` | 16 | 是 |
| 公众号草稿 | `tests/test_wechat_draft.py` | 15 | 是 |
| 公众号指标 | `tests/test_wechat_metrics.py` | 11 | 是 |
| SAU 登录 | `tests/test_sau_login.py` | 9 | 是 |
| 交付门禁 | `tests/test_delivery_gate.py` | 7 | 是 |
| 付费请求租约加固 | `tests/test_paid_lease_hardening.py` | 24 | 是 |
| X 日常运营 | `tests/test_x_daily.py` | 15 | 是 |
| 视频平台 | `tests/test_video_platforms.py` | 30 | 是 |
| 平台状态同步 | `tests/test_platform_status_sync.py` | 9 | 是 |
| 工作流契约 | `tests/test_workflow_contract.py` | 8 | 是 |
| 工作流门禁 | `tests/test_workflow_gate.py` | 11 | 是 |
| 发布回填 | `tests/test_publish_backfill.py` | 13 | 是 |
| 治理检查 | `tests/test_governance_checks.py` | 16 | 是 |
| 治理账本 | `tests/test_governance_ledger.py` | 列表驱动 | 是 |
| 动效链契约（#587） | `tests/test_motion_chain_contracts.py` | 已接入 CI | 是 |
| M5 发音门禁（#291） | `tests/test_m5_pronunciation.py` | 3 | 是 |
| Content Bundle 契约 | `tests/test_content_bundle_contract.py` | 13 | 是 |
| Easel 宿主门禁 | `tests/test_easel_host_guard.py` | 27 | 是（当前工作树） |
| Easel bootstrap 回滚保护门禁 | `tests/test_easel_bootstrap_guard.py` | 11 | 是（当前工作树） |
| Easel 运行时安全（切换角色、宿主树、路径别名、verb_prefix） | `tests/test_easel_runtime_safety.py` | 16 | 是 |
| Easel 工作台 overlay、来源可重建性与前端完整性 | `tests/test_easel_workbench_overlay.py` | 45 | 是（当前工作树） |
| Easel 工作台干净重建与归档安全 | `tests/test_easel_workbench_rebuild.py` | 5 | 是（当前工作树） |
| Easel 离线任务 API、框架与回执 | `tests/test_easel_offline_task.py` | 18 | 是（当前工作树） |
| Bundle 双格式 handoff | `tests/test_bundle_two_formats.py` | 14 | 是 |
| 图文工作流 | `tests/test_graphic_workflow.py` | 14 | 是 |
| coding-agent 驱动 | `tests/test_agent_driver.py` | 29 | 是 |
| Skill doctor | `tests/test_skill_doctor.py` | 列表驱动 | 是 |
| Skill 引用完整性 | `tests/test_skill_references.py` | 6 | 是 |
| Skill 路由能力 | `tests/test_skill_router_capabilities.py` | 列表驱动 | 是 |
| Skill 执行授权 | `tests/test_skill_execution_authorization.py` | 列表驱动 | 是 |
| 受管 media-use 状态 | `tests/test_skill_execute_status.py` | 列表驱动 | 是 |
| 可信授权来源 | `tests/test_trusted_grant_source.py` | 列表驱动 | 是 |
| 执行门禁 | `tests/test_execution_gate.py` | 列表驱动 | 是 |
| 写文案前预研门禁 | `tests/test_precopy_research.py` | 25 | 是 |
| 平台统一矩阵（#520） | `tests/test_unified_platform_matrix.py` | 15 | 是 |
| 公众号 M1 就绪（#521） | `tests/test_gzh_m1_readiness.py` | 12 | 是 |
| Easel 交接审计（#173） | `tests/test_easel_handoff_audit.py` | 7 | 是 |
| 双草稿视图（#522） | `tests/test_dual_draft_view.py` | 15 | 是 |
| 脱敏诊断包（#523） | `tests/test_diagnostic_bundle.py` | 8 | 是 |
| 内容拆解（#524） | `tests/test_content_breakdown.py` | 11 | 是 |
| Phase 2 扩展（#525） | `tests/test_phase2_extensions.py` | 12 | 是 |

CI 还运行策略、文档、i18n、空白、子进程与 receipt-secret 检查。媒体 Provider 套件使用假传输，不会调用真实 Provider。依赖 `ffmpeg`、`Pillow`、media-use 运行时或被忽略产物的套件可能在本地跳过；需检查可用性/skip 输出。CI 会安装 `Pillow` 和 ffmpeg 并报告可用性。

## 新增测试套件

1. 只有在明确证明存在覆盖缺口时才新增 `tests/test_<area>.py`，并沿用独立脚本模式。
2. 在 `config/ci/test-suites.json` 新增清单条目，写明准确的 `mode`（`standalone` 或 `pytest`），并用 `python scripts/run_ci_tests.py --verify-coverage` 校验。
3. 当已核实事实变化时，更新本清单和 `docs/CURRENT-STATE.md`。
4. 准备 PR 时运行新增套件和完整 PR 门禁，而不是每次中间修改都重复执行。

## 计划中

- 面向更多跨仓库 `SourceArtifact` 适配器的契约测试；路由层与一个 GitHub 适配器已在 `main`。
- 发布路径的回归套件 —— 在出现真实平台 URL 之前没有可断言的证据。

上表是下限而非完整枚举。2026-12-08 在 `origin/main` `7afd0c9d` 上核实：133 个跟踪套件、
133 个具名 Python CI 步骤。2026-12-12 在 `integration/m1-p0-20261212` 分支上核实：137 个跟踪套件、
137 个具名 Python CI 步骤。当前检出数量以 `git ls-files 'tests/test_*.py'` 为准；
未在 CI 中具名的套件永远不会运行。

运营策划 V1（#216）：本地需求与同行案例、建议选题评分、成本分级、原生变体、日历与系列规划；不改变研究、版权或发布门禁。详见 [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

#211/#208 候选分支：从现有已审核 VIDEO 文案逐字派生 GRAPHIC_TEXT，共享文案 ID、研究/文案摘要、Bundle、claim/evidence 绑定；独立素材与审核。新增六个非 X 平台离线打包入口，不创建平台草稿、升级状态或发布。X 与小红书图文排除；当前仅同仓 projects/、同 Bundle、同账号 treatment、同主题的逐字派生，已通过 PR #219 合并到 `main`（12f9065d）；#211/#208 已于 2026-12-09 在离线 AC 复核后关闭，真实双格式验收由 #199 跟踪。

### 视频增长诊断回归

`python tests/test_editorial_diagnostics.py`：合成数据覆盖同组匹配、缺失/零值、重复身份、付费与时间窗排除、工时和同行基线。显式接入 CI；不验证真实账号指标。

#215：Future Intelligence 单片 30–300 秒，默认策划90秒；同步 Easel 生成式 profile 摘要（历史安装快照不变）；保留其他账号及审批边界。`python tests/test_fi_duration_policy.py` 已接入 CI。

`python tests/test_editorial_daily.py`：合成数据覆盖预算、需求链接分类、已路由排除、草稿审核建议、过期和路径拒绝；接入 CI，不代表实际内容验收。

`python tests/test_editorial_issue_signals.py`：合成数据验证公开 Issue 预览、错误仓库/PR/不完整响应拒绝、选择与去重。离线测试不验证真实网络搜索。

已有 test_video_metric_intake.py 增加数据覆盖、未知/自然流量、缺失/零值、重复拒绝测试；仅合成数据。

已有 test_editorial_experiments.py 增加预注册主指标/工时护栏通过、回退、数据不足回归；不声称随机实验或真实运营成果。

已有 `tests/test_shared_copy.py` 增加原生改写草稿、证据篡改/过期拒绝回归；仅合成测试，原生产逐字共享门禁不变。

已有 `tests/test_editorial_peers.py` 增加同行表达手法同组对照、对照不足及未知案例拒绝测试；仅合成数据。

已有 test_production_gates.py 增加成本范围阻断（在输入物化/生产之前）及 L2 dry-run；不真实渲染或消费额度。

已有 test_editorial_workspace_series.py 增加每日排产面板集成、CSV 与路由无写入回归。

已有 test_editorial_workspace_series.py 增加系列排期缺口、路由回执区分及来源重复提示回归；仅合成数据。

已有 test_shared_copy.py 增加审核后原生文件导出、重放、草稿/素材篡改阻断及 HTML 转义回归；仅合成数据。

已有 test_editorial_workspace_series.py 增加本地生命周期、回收窗口、范围不匹配及工作流只读检查；仅合成数据。
