# Current State

[English](CURRENT-STATE.md) | [简体中文](CURRENT-STATE.zh-CN.md)
> Last verified: 2027-01-03, base `main` @ `e12b94be` on branch `chore/gov-closeout-and-fix-581` (PR #602 merged; Issue #581 CI isolation & branch-registry reconciliation).

**Verification log:**

- **2027-01-03** on `chore/gov-closeout-and-fix-581` (base `origin/main` @ `e12b94be`, post-PR #602 squash merge): Spec #596 (`#597`–`#600`) merged into `main` via PR #602 (`e12b94be`, 197/197 CI green); archived and closed superseded legacy PRs (`#601`, `#595`, `#559`, `#551`, `#423`) and unregistered `research/video-line-workbench` with pushed `archive/branch-*` tags; fixed Issue `#581` in `scripts/run_ci_tests.py` (`pytest` mode per-suite `--basetemp` and `TMP`/`TEMP`/`TMPDIR` isolation, verified by `tests/test_ci_parallel_runner.py` 12/12); reconciled `config/governance/branch-registry.json` (216 branches, 0 expired through `2027-01-25`). 30s+ live dual-account TTS/ASR and named human review remain `NOT_RUN`.
- **2027-01-03** on stacked Spec #596 slices (`feat/597-custom-scene-16x9` → `feat/598-virtual-camera-captions` → `feat/599-audio-rhythm-sfx` → `feat/600-dna-blueprints-e2e`; base `origin/main` @ `38e2747d`, merged via PR #602 as `e12b94be`): T1 (#597) unlocks `1920x1080` (16:9) canvas and fail-closed project-local `custom_scene` HTML/SVG/GSAP injection (`NON_REAL_SOURCE_KINDS` includes `"custom_scene"`); T2 (#598) adds declarative `virtual_camera` staging (`zoom_to`, `pan_to`, `focus_boxes`, `dual_asset_id`) and WCAG-AA `caption_theme` (`pill`, `stroked-clean`, `chalkboard-minimal`); T3 (#599) adds `trim_wav_edge_silence` + `tight_silence` (<=0.20s gaps), deterministic 5-cue `sfx_pack.py` (`whoosh`/`pop`/`click`/`thump`/`chime`) and `<audio id="sfx-...">` cues; T4 (#600) aligns both account DNAs/prompts to HyperFrames 0.10.84 16:9 + six-column benchmarks and adds starter `scene_blueprints.py` (`explore_hook_25d`, `build_chalkboard_flow`). Verified offline (`test_video_v2_compose.py` 200/200, `test_account_dna.py` 43/43, `check_account_dna.py` PASS, `test_strategy_sync.py` 5/5, and two end-to-end 16:9 real HyperFrames renders with `check=OK(0)`, two-pass loudnorm `-13.9 LUFS` / `TP <= -3.7 dBTP`, `delivery_qc=PASS`); 30s+ live dual-account TTS/ASR and named human review remain `NOT_RUN`.
- **2027-01-02** main @ `4fc1d068` (PR #591): HyperFrames derivation scenes can retain two comparison rows. Full dual-account delivery acceptance remains pending (#556, #199).
- **2027-01-01** on branch `refactor/video-chain-optimize-20270101` (main @ `3e583b7b`; PR #589 squash-merged 2027-01-01T11:16:35Z; video-chain optimisation PR #590; ADR-031, Spec #582; T4 #586 / T5 #587 landed in PR #588): the unified HyperFrames 0.10.84 v2 chain is the only full-episode route — `make_content.py check` → `make_content.py run --project <dir> --mode STRICT` → `video_deliver.py pack`, with `render_video_v2.py` calling the same `src/contentops/workflow/video_production.py` producer and writing `receipts/produce-video.json` (`contentops.produce-video/v2`), `qc-report-<slug>.json`, `visual-gate.json`, pending `human-review.json` and the reference sidecar `assets/captions/default.srt`; per-line subscription TTS (`MiniMaxMPlanProvider`, DNA voice `founder_primary_v1` / `speech-2.8-hd`) or explicit `--narration external-audio --narration-audio <path>`; policy-authorized word-level `asr-1.0` recorded in `receipts/asr-usage.json`; recorded BGM policy `bgm_policy` (`none`/`library`/`local-asset`) is resolved fail-closed by `production_gates.resolve_bgm` — library tracks come from `config/media/bgm-library.json`, `make_content.py run` forwards the resolved BGM file to the producer (`local-asset` requires a recorded `--bgm-audio` project file plus `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK`; `BGM_CHOICE_STALE` guards changes after preflight; `receipts/make-content.json` records a host-path-free `bgm` block; `render_video_v2.py --bgm` stays the direct explicit-file override); H3 avatar bookends retired (`AVATAR_BOOKENDS_RETIRED`); M5/Easel/V1/evidence-package/M4.5/demo routes deleted in #587 and the residual M5 motion/preflight cluster (`m5_motion_stage.py`, `motion_backend.py`, `m5_preflight.py`, `m5_account_dna.py`, `m5_media_use_stage.py`) deleted in PR #589; the v2 producer refuses a dirty main checkout (`ensure_writable_checkout`, `DirtyCheckoutError` / `DIRTY_MAIN_CHECKOUT`) before any write and its prerelease gate fails closed `V2_PRONUNCIATION_UNSUPPORTED` on any non-empty `pronunciation` value; `config/media/video-master-chain.json` pins `tts_model` `speech-2.8-hd` and `decision_refs` includes ADR-031; Easel is the loopback workbench reference only; 197 CI suites enumerated (197/197); zero-paid formal smoke recorded in `research/v2-unified-chain-smoke-2027-01-01.md` with a state-recognition appendix (`contentops.py next --project`); 30 s+ live dual-account TTS/ASR and named human review `NOT_RUN`; remote Actions `NOT_RUN`.
- **2027-01-01** on branch `feat/574-master-chain-capability` (base `main` @ `d0e08364`; Spec #574, ADR-029; Refs #550 #556 #561 #251): added `config/media/video-master-chain.json` + `master_chain_profile.py` (`profile_sha256` bound into `compose-v2.json`, `OFF_MAIN_CHAIN_ENGINE` guard, pin checks against `hyperframes_runtime.VERSION` and npm `package.json`); `hf_scene_templates.py` adds `formula_reveal`/`derivation` (Manim recipe semantics, shared anchor untweened, non-overlapping Transform handoff), official safe-area layout and `font_size_px` budgets measured via Pillow `getbbox` + 1.0em CJK floor; `plan_scenes` adds camera moves (max 2 consecutive `push`), optional `caption_track` word anchors (`timing_source=word-anchor`) and per-scene `highlight_terms` on the single captions track (W2 `visibility:hidden` caption bug fixed); `master_chain_qc.py` adds two-pass `linear=true` loudnorm with canonical ebur128 verification (`measure_audio`, target −14±1 LUFS, TP ≤ −1.5 dBTP exact), `yuv420p`/BT.709/`+faststart` (`moov<mdat`) checks, pre/post full decode and duration checks on the exact staged `final/` bytes, and self-written rhythm metrics (`source: suggested`, `hard_gate: false`, `ADVISORY_FAIL` never sets `production_ready`). Local zero-paid 15.1s five-template real render smoke passed (`hyperframes check` `state=OK` with 0 errors in all 7 domains; ebur128 −19.9→−14.0 LUFS, TP −1.8 dBTP; `moov=32 < mdat=17140`; SHA match; captions pixel-verified). Details in `research/v2-master-chain-capability-smoke-2027-01-01.md` and ADR-029. Legacy M5/`make_content.py run` cutover was superseded by ADR-031 and deleted in #587; 30 s+ dual-account formal run and human review remain `NOT_RUN`.
- **2026-12-31** on branch `feat/video-chain-v2-consolidation` (base `main` @ `f229bd4b`): ADR-026/027/028 recorded — HyperFrames 0.10.84 is the single episode render line (`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`; Remotion templates are component source only, no `remotion render`; Easel retired from rendering and kept as the native loopback workbench via `scripts/easel_workbench.py`); MiniMax subscription `asr-1.0` with a human-signed policy (`scripts/asr_authorize.py`, `asr_policy.py`) replaces the unconditional `ONLINE_ASR_BLOCKED` and `produce-video` routes through `make_content.py run --mode STRICT`; QUALITY-STANDARD corrected (evidence floor by DNA/content type) plus the `contentops.media.aigc_disclosure` manifest; legacy render entries removed (`render_film.py`, `animation_preview.py`, `build_motion_film.py`, code-animation sample driver/packager/split, `huashu_motion.py` CLI and `media/huashu_motion.py`); 207/207 suites enumerated in `config/ci/test-suites.json`. Offline verification only: the 30 s+ live account run, live renders, platform delivery and provider egress remain `NOT_RUN`. The Video row now names the v2 master chain as the render line and the Easel workbench as non-render.
- **2026-12-30** on private `main` at `fe1e2b81` (PR #566 merged: OSS Phase 1/2 offline acceptance gaps closed and the OSS CLIs wired into `scripts/contentops.py`; PR #553 merged `X-SuperPlay-Strategy` into `strategy/` with 94 base + 2 cherry-picked linear commits + `legacy-archive/`; `x_growth_contract.py` widened to both primary X accounts + legacy alias; `check_platform_status_sync.py` defaults `--strategy-root` to `<repo-root>/strategy`; R4/R5/R8 acceptance gaps closed). Offline verification only; remote Actions `NOT_RUN` (Billing & plans); live platform delivery, renders, provider egress and human acceptance remain `NOT_RUN`.
- **2027-01-01** on private `main` at `f229bd4b` (Issue #570 adds the deliverable storage destination module (`local`, Feishu via `lark-cli`, Google Drive via `rclone`, Baidu via `bdpan`) with dry-run default, sensitivity/cross-border/overwrite gates, read-back verification and path-free receipts; `video_deliver.py pack` has an optional post-pack storage step; offline adapter tests only, live cloud transfers `NOT_RUN`). Offline verification only; remote Actions `NOT_RUN` (Billing & plans); live platform delivery, renders, provider egress and human acceptance remain `NOT_RUN`.

The [approved dual-account video production plan](VIDEO-EDITORIAL-PRODUCTION-PLAN.md) sets the editorial baseline for six columns. The table below describes the currently executable route.

## What runs

| Area | Verified repository capability | Operational reference |
| --- | --- | --- |
| Research and shared production | Account routing, signed pre-copy research, linked claims and evidence, reviewed copy, and Bundle handoff. `make_content.py` is the stable production entry. | [Lifecycle](CONTENT-LIFECYCLE-STAGES.md) · [Research](PRECOPY-RESEARCH.md) · [Runbook](RUNBOOK.md) |
| Graphic and text | Seven platforms and two accounts can be planned as 14 targets. The shared delivery brief, native packaging, applicable draft checks and account lock are implemented. Offline validation has passed. | [Platform delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) · [Platform status](PLATFORM-INTEGRATION-STATUS.md) |
| X editorial | Manual posting for short posts (`MANUAL_ONLY`) plus draft-only `wechatsync:x` sync for X Articles (never publishes), with account-scoped packaging, draft suggestions and local metrics review. Confirmed handles and alias rules are maintained in the delivery spec. | [X entry and identity](SPEC-PLATFORM-DELIVERY-AUTOMATION.md#24-x-身份隔离) · [X local learning](X-LOCAL-LEARNING-LOOP.md) |
| Video | HyperFrames 0.10.84 is the single episode render line (unified v2 master chain: `scripts/make_content.py run --mode STRICT` and `scripts/render_video_v2.py` both call `src/contentops/workflow/video_production.py` over `video_v2_compose.py`); Remotion templates are component source only; Easel is retired from rendering and kept only as the native loopback workbench (`scripts/easel_workbench.py`). Per-line subscription TTS (`MiniMaxMPlanProvider`, DNA voice/model) or explicit external narration audio; MiniMax subscription `asr-1.0` with a human-signed project policy is the ASR detector; H3 avatar bookends are retired (`AVATAR_BOOKENDS_RETIRED`). Receipts are `receipts/produce-video.json` (`contentops.produce-video/v2`), `qc-report-<slug>.json`, `visual-gate.json`, pending `human-review.json` and the reference sidecar `assets/captions/default.srt`. The legacy M5/Easel/V1/evidence-package routes were deleted per ADR-031 (#587); the residual M5 motion/preflight cluster was deleted in the post-merge review follow-up (PR #589). The unified producer refuses a dirty main checkout (`DirtyCheckoutError` / `DIRTY_MAIN_CHECKOUT`) before any write, its prerelease gate fails closed `V2_PRONUNCIATION_UNSUPPORTED` on cue-level `pronunciation` overrides, and the master-chain profile pins `tts_model` `speech-2.8-hd` with `ADR-031` in `decision_refs`. Recorded BGM policy (`bgm_policy` `none`/`library`/`local-asset`) is resolved fail-closed by `production_gates.resolve_bgm`; `make_content.py run` forwards the resolved file to the producer (`local-asset` needs a recorded `--bgm-audio` project file and `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK`; `BGM_CHOICE_STALE` guards changes after preflight; host-path-free `bgm` block in `receipts/make-content.json`); `render_video_v2.py --bgm` stays the direct explicit-file override; the library catalog is `config/media/bgm-library.json`. Video QC, native delivery packs and human review are available. Dual-account real delivery has acceptance work pending; the 30 s+ live account run is `NOT_RUN`. | [Quality standard](QUALITY-STANDARD.md) · [Real video acceptance](REAL-DELIVERY-ACCEPTANCE.md) |
| Operations | The daily brief reads editorial and platform planning, the graphic target matrix and account style samples. Local metrics intake, experiment review and reader feedback intake are available. | [Editorial operations](EDITORIAL-OPS.md) · [Metrics review](METRICS-REVIEW.md) |
| OSS capabilities and interfaces | Six read-only Phase 1 deliverables (platform matrix, dual-draft view, redacted diagnostic bundle, offline 3-tier content breakdown, GZH M1 readiness preflight, Easel handoff/AGPL audit) are inspectable offline, including through `contentops.py` subcommands. The seven Phase 2 extension interfaces (`readonly_mcp_write`, `auto_publish`, `multipost_bridge`, `online_scraper`, `auto_reply`, `proxy_fingerprint`, `outbound_alerts`) are `default_enabled=false` and require an explicit scoped `ExtensionApproval`; approving a design never enables them. | [OSS capability interfaces](OSS-CAPABILITY-INTERFACES.md) · [Runbook](RUNBOOK.md) |
| Storage delivery | Finished files or directories can be copied to a configured destination (`local`, Feishu Drive, Google Drive, Baidu Netdisk) through `scripts/storage_deliver.py`, with dry-run by default, sensitivity/cross-border/overwrite gates, read-back verification and a receipt. `video_deliver.py pack` accepts an optional post-pack storage step. Offline adapter tests only; live cloud transfers remain `NOT_RUN`. | [Storage delivery](STORAGE-DELIVERY.md) · [Runbook](RUNBOOK.md) |

All live platform drafts, readback and publication, real workbench handoff/render, and provider egress remain `NOT_RUN`. Offline OSS suites pass locally; passing them is not live acceptance, and `production_ready` / `publish_authorized` remain `false`.

The current Easel pin is `v0.3.0` at `bb3c8ff0463f`. TrendRadar is pinned to `v6.11.0` at `ceabb027`. Availability on a given host depends on its installed runtime and permitted configuration. [Easel lock](../runtime/easel.lock.json) · [TrendRadar lock](../runtime/trendradar.lock.json)

`resolve_easel.py --bootstrap` targets the active engine's declared pin root and fails closed before mutation when that root overlaps another declared engine root (for example the v0.2.1 rollback at `.runtime/easel`) or traverses a symlink/junction alias. `bootstrap.ps1` and `bootstrap.sh` perform their existing toolchain and lock-file checks and then delegate to the same guarded resolver, propagating its exit code. This is repository code behavior verified with synthetic fixtures, static checks and parse-only native syntax checks only; no live runtime re-bootstrap was performed.

## Live acceptance

- **Graphic and text.** WeChat Official Account, Zhihu, CSDN, X, Juejin, Toutiao and Weibo use a common set of acceptance outcomes: native handoff, human publication and URL, observed metrics, feedback review and asset capture. Live acceptance lacks recorded completion on the reviewed baseline (`NOT_RUN`). See the [delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) and [open issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) for work scoped by platform, account and action.
- **Video.** Review the exact final artifact, including subtitles, audio and footage rights. Record human acceptance and actual delivery separately. The dual-account case is tracked in [#199](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/199).
- **Learning and assets.** Use verified publication, metrics and consented feedback as input to the next editorial decision. Knowledge projection and derived analytics are proposed. [Audience feedback #224](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/224) · [Knowledge and analytics spec](SPEC-KNOWLEDGE-AND-ANALYTICS.md)

## Where to verify

| Question | Source |
| --- | --- |
| What is open or merged? | [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) · [Pull requests](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls) |
| Which platform actions and account scopes are supported? | [Platform status](PLATFORM-INTEGRATION-STATUS.md) · [Graphic config](../config/platforms/graphic-platforms.yaml) · [Video config](../config/platforms/video-platforms.yaml) |
| What proves a run or policy change? | A receipt for the exact operation and artifact, the adopted spec or ADR, and the linked acceptance issue. Use the [test plan](TEST-PLAN.md) for verification scope. |
| Where are older states and validation details? | [2026-12-22 frozen English record](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.md) · [Chinese record](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.zh-CN.md) · [Documentation index](INDEX.md) |

### Git — 2027-01-03

Historical Issue #258 verification baseline: `main` @ `fa527ff5`. The current baseline is listed below.

| Item | Status |
|---|---|
| Default branch | main @ `e12b94be` (origin/main, includes merged Spec #596 / PR #602) |
| Active maintenance slice | `chore/gov-closeout-and-fix-581`: fixes Issue #581 (`scripts/run_ci_tests.py` per-suite `pytest` `--basetemp` + `TMP`/`TEMP`/`TMPDIR` isolation) and reconciles `config/governance/branch-registry.json` after PR #602 merge and archival of superseded legacy PRs (`#601`, `#595`, `#559`, `#551`, `#423`, `research/video-line-workbench`). |

### Git — 2027-01-02

Historical Issue #258 verification baseline: `main` @ `fa527ff5`. The current baseline is listed below.

| Item | Status |
|---|---|
| Default branch | main @ `4fc1d068` with merged six-column plan PR #591 |
| Video slice | #550 holds both paper storyboards. The #556 [comparison receipt](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/556#issuecomment-8285069624) records the slice scope. |

### Git — 2027-01-01

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot; current baseline `3e583b7b` in table below).

| Item | Verification baseline |
| --- | --- |
| Default branch | main @ `3e583b7b` (origin/main; PR #589 squash-merged 2027-01-01T11:16:35Z, parent `f7e7fbe8`, remote branch `fix/582-final-review-20270101` deleted; includes PR #588) |
| Branch | `refactor/video-chain-optimize-20270101` (video-chain optimisation round, PR #590, based on `3e583b7b`; Spec #582; ADR-031; Refs #582 #588 #589 #251) |
| Storage module | `config/storage/destinations.json`, `src/contentops/storage/`, `scripts/storage_deliver.py`, `docs/STORAGE-DELIVERY.md`, ADR-024; `tests/test_storage_delivery.py` offline checks |
| Master chain & pin | Unified HyperFrames 0.10.84 v2 producer `src/contentops/workflow/video_production.py` via `make_content.py run --mode STRICT` / `render_video_v2.py` → `video_deliver.py pack`; receipts `contentops.produce-video/v2`, `qc-report-<slug>.json`, `visual-gate.json`, pending `human-review.json`, reference SRT `assets/captions/default.srt`; per-line TTS (`MiniMaxMPlanProvider`, DNA `founder_primary_v1`/`speech-2.8-hd`) or external audio, authorized word ASR (`transcribe_words_authorized`, `receipts/asr-usage.json`); H3 bookends retired (`AVATAR_BOOKENDS_RETIRED`); M5/Easel/V1/evidence-package/M4.5/demo routes deleted in #587 and the residual M5 motion/preflight cluster (`m5_motion_stage.py`, `motion_backend.py`, `m5_preflight.py`, `m5_account_dna.py`, `m5_media_use_stage.py`) deleted in PR #589 (ADR-031); dirty main checkout refused before any write (`ensure_writable_checkout`, `DirtyCheckoutError` / `DIRTY_MAIN_CHECKOUT`); v2 prerelease gate fails closed `V2_PRONUNCIATION_UNSUPPORTED` on non-empty `pronunciation`; Easel loopback workbench only; contract `config/media/video-master-chain.json` (`tts_model` `speech-2.8-hd`, `decision_refs` includes `ADR-031`, canonical profile sha256 `8ab90d568054635613f7bfad08e2e578a9239d1d8f60fb799f5abb153e0ceb3c`); recorded BGM policy resolved fail-closed by `production_gates.resolve_bgm` (`none`/`library`/`local-asset`; library catalog `config/media/bgm-library.json`; `local-asset` requires a recorded `--bgm-audio` project file and `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK`; `make_content.py run` forwards the resolved file, `BGM_CHOICE_STALE` guards drift after preflight, host-path-free `bgm` block in `receipts/make-content.json`; `render_video_v2.py --bgm` direct override unchanged); pre-promotion two-pass loudnorm (ebur128 verified) and yuv420p/BT.709/+faststart hard gates; 197/197 CI suites enumerated in `config/ci/test-suites.json` |
| Host readiness | `local` READY; `feishu` NOT_CONFIGURED; `google_drive` / `baidu` `TOOL_NOT_INSTALLED` |
| Not run | 30 s+ live dual-account TTS/ASR formal render and named human review `NOT_RUN`; remote Actions `NOT_RUN`; `visual_qc` suggested thresholds not hard-gated pending #561; live cloud uploads `NOT_RUN` |

### Git — 2026-12-31 (video line v2 consolidation — branch `feat/video-chain-v2-consolidation`)

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot).

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `f229bd4b` (PR #569 merged: #258 anchor restored in this file) |
| Branch | `feat/video-chain-v2-consolidation` (15 commits ahead of `main`, Draft PR); ADR-026/027/028 recorded; HyperFrames 0.10.84 v2 master chain merged; legacy render entries retired; 11 stale Tier-1 docs synced bilingually |
| Offline checks | `python scripts/dev_check.py` 13/13 local checks pass; 207/207 suites enumerated in `config/ci/test-suites.json` |
| Not run | Remote GitHub Actions `NOT_RUN`; 30 s+ live account run, live renders, platform delivery, provider egress and named human acceptance remain `NOT_RUN` |

### Git — 2026-12-30 (OSS Phase 1/2 acceptance closeout)

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot).

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `fe1e2b81` (PR #566 merged: closed OSS Phase 1/2 offline acceptance gaps and wired `extensions_status`, `diagnostic_bundle`, `content_breakdown`, `easel_handoff_audit` and `gzh_m1_readiness` into `scripts/contentops.py`) |
| Offline OSS suites | 7 suites pass locally: unified platform matrix 15/15, GZH M1 readiness 12/12, Easel handoff audit 7/7, dual draft view 15/15, diagnostic bundle 8/8, content breakdown 11/11, Phase 2 extensions 12/12; 203/203 suites enumerated in `config/ci/test-suites.json` |
| Phase 2 interfaces | 7 default-OFF extension interfaces (`default_enabled=false`); no interface enabled; live actions `NOT_RUN` |
| Not run | Remote GitHub Actions `NOT_RUN` (Billing & plans payment/spending limit); live platform drafts/readback/publication, real renders, provider egress and named human acceptance remain `NOT_RUN` |

### Git — 2026-12-30 (Strategy consolidation & private switch)

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `0d95aae2` (private repo; `X-SuperPlay-Strategy` merged into `strategy/` via PR `#553` with 94 base + 2 cherry-picked linear commits + `legacy-archive/`, then archived and removed after full backup verification) |
| Sync & wiring | `tests/test_strategy_sync.py` wired into `scripts/dev_check.py` and `config/ci/test-suites.json` (covers 20-platform coverage, `check_docs.py`, 51 `strategy/tests`, `check_platform_status_sync.py --strict`, parsed-YAML X account parity) |
| Cross-repo refs | `OPC-Blueprint` PR `#225` and `Personal-OS` PR `#53` merged |
| Not run | Remote GitHub Actions `NOT_RUN` (Billing & plans payment/spending limit); live platform delivery, renders, provider egress and named human acceptance remain `NOT_RUN` |

### Git — 2026-12-29 (governance ledger closeout)

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `3a8e74fe` (full `3a8e74fe06148a3ed688c1c0f4622379c1add64f`, protected) |
| Merged PRs | `#519` (`feat/423-c-abroll-authority`, `939b786b`), `#526` (`feat/520-unified-platform-matrix`, `ea3f2b7e`), `#527` (`feat/522-local-ops-dual-drafts`, `24f0ad50`), `#528` (`feat/523-diagnostic-bundle`, `a34e9fe1`), `#529` (`feat/524-content-breakdown`, `abee03a5`), `#530` (`feat/423-c2-cue-asr-width`, `0e8d5033`), `#531` (`feat/521-gzh-m1-readiness`, `cc1643f5`), `#532` (`feat/173-easel-handoff-audit`, `69430d23`), `#533` (`feat/525-phase2-extension-interfaces`, `3a8e74fe`); all nine registry entries reconciled from `active` to `merged` |
| Open PRs | 1: `#423` Draft (`feat/video-reviewed-platform-chain`); this closeout PR `#542` (`fix/534-governance-ledger-worktree`, issue `#534`) self-registered as `active` while open |
| Open Issues | 29 (observed read-only on 2026-12-29) |
| Remote branches | 2 on `origin` (`main`, `#423` branch); `#423` and self-registered `#542` are `active`; no unregistered remote branch |
| Registry entries | 190 (1 persistent, 2 active, 141 merged, 16 archived, 30 closed) |
| Ledger check | `scripts/check_governance_ledger.py --compare-head` resolves linked-worktree HEAD SHA in pure Python (`gitdir`, `commondir`, `refs`, `packed-refs`); malformed pointer falls back to `unavailable` |
| Not run | Offline checks only; real platform delivery, real renders, provider egress and named human acceptance remain `NOT_RUN` |

### Git — 2026-12-29 (previous baseline: remote branch archive and deletion pass)

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `15d951eb` (full `15d951eb8292da5e4f6c1f7bed0e5435db4cebd0`, protected; base before PR #518) |
| Remote branch cleanup | 25 non-main `closed`/`archived` remote branches archived to annotated tags `archive/branch-<slug>-<sha8>` on `origin` (25/25 commit SHAs verified) and deleted from `origin` (`25 deleted, 0 failed`) |
| Registry entries | 179 before self-entry, 180 including PR #518's self-entry (1 persistent, 2 active, 131 merged, 16 archived, 30 closed) |
| Not run | Offline checks only; real-account platform delivery, real render, provider egress and named human acceptance remain `NOT_RUN` |
