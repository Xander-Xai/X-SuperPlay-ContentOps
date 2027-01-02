# Architecture

[English](ARCHITECTURE.md) | [简体中文](ARCHITECTURE.zh-CN.md)


> Last verified: 2027-01-03 (16:9 canvas unlock and fail-closed `custom_scene` injection, Spec #596 / T1 #597; detail in the verification log below).

**Verification log:**

- **2027-01-03**: `video_v2_compose.py` adds `resolve_canvas` (`1080x1920` default + `1920x1080` horizontal) and `load_custom_scene_templates` (project-local `.json`/`.html` fragments injected into the single paused GSAP timeline with asset path rewriting and fail-closed path/safety/evidence checks; Spec #596, T1 #597).
- **2027-01-02**: The existing HyperFrames `derivation` template owns retained comparison rows and schedules both reveals on the unified v2 timeline (#556).
- **2027-01-01** on branch `feat/unified-video-master-chain` (ADR-031, Spec #582; T4 #586 / T5 #587): the unified HyperFrames 0.10.84 v2 producer `src/contentops/workflow/video_production.py` is the only episode route, invoked by `scripts/make_content.py run --mode STRICT` and `scripts/render_video_v2.py`; per-line subscription TTS (`MiniMaxMPlanProvider`, DNA voice `founder_primary_v1` / `speech-2.8-hd`) or `--narration external-audio --narration-audio <path>`, word-level `asr-1.0` authorized by a human-signed `asr_policy` (`transcribe_words_authorized`, `receipts/asr-usage.json`); receipts `receipts/produce-video.json` (`contentops.produce-video/v2`), `qc-report-<slug>.json`, `visual-gate.json`, pending `human-review.json` and reference sidecar `assets/captions/default.srt` (captions stay the native `hyperframes_captions_track/v1`); H3 avatar bookends retired (`AVATAR_BOOKENDS_RETIRED`); the M5/Easel/V1/evidence-package/M4.5/demo routes and `assemble_easel.py` were deleted in #587; Easel remains the loopback workbench reference only. Post-merge review follow-up PR #589 deleted the residual M5 motion/preflight cluster (`m5_motion_stage.py`, `motion_backend.py`, `m5_preflight.py`, `m5_account_dna.py`, `m5_media_use_stage.py`) with its dead callers (`production_gates._effective_motion_backend`, `motion_planner.build_auto_plan`, `m5_storyboard_stage.stage_storyboard`); `motion_planner.py` now keeps only `MotionPlanError`, `_topic_kind`, `_labelled_steps`, `fit_cues_to_retained_slot`, and `m5_storyboard_stage.py` keeps alignment/slot/validation helpers. `produce_video_v2` refuses a dirty main checkout via `ensure_writable_checkout` (`DirtyCheckoutError` / `DIRTY_MAIN_CHECKOUT`) before any write, its prerelease gate fails closed `V2_PRONUNCIATION_UNSUPPORTED` on any non-empty `pronunciation` value, and `config/media/video-master-chain.json` pins `tts_model` `speech-2.8-hd` with `ADR-031` in `decision_refs`; 197/197 CI suites.
- **2027-01-01** on branch `feat/574-master-chain-capability` (Spec #574, ADR-029; Refs #550 #556 #561 #251): added `config/media/video-master-chain.json` + `master_chain_profile.py` (`profile_sha256` bound into `compose-v2.json`, `OFF_MAIN_CHAIN_ENGINE` guard, pin checks against `hyperframes_runtime.VERSION` and npm `package.json`); `hf_scene_templates.py` adds `formula_reveal`/`derivation` (Manim recipe semantics, shared anchor untweened, non-overlapping Transform handoff), official safe-area layout and `font_size_px` budgets measured via Pillow `getbbox` + 1.0em CJK floor; `plan_scenes` adds camera moves (max 2 consecutive `push`), optional `caption_track` word anchors (`timing_source=word-anchor`) and per-scene `highlight_terms` on the single captions track (W2 `visibility:hidden` caption bug fixed); `master_chain_qc.py` adds two-pass `linear=true` loudnorm with canonical ebur128 verification (`measure_audio`, target −14±1 LUFS, TP ≤ −1.5 dBTP exact), `yuv420p`/BT.709/`+faststart` (`moov<mdat`) checks, pre/post full decode and duration checks on the exact staged `final/` bytes, and self-written rhythm metrics (`source: suggested`, `hard_gate: false`, `ADVISORY_FAIL` never sets `production_ready`). Local zero-paid 15.1s five-template real render smoke passed (`hyperframes check` `state=OK` with 0 errors in all 7 domains; ebur128 −19.9→−14.0 LUFS, TP −1.8 dBTP; `moov=32 < mdat=17140`; SHA match; captions pixel-verified). Details in `research/v2-master-chain-capability-smoke-2027-01-01.md` and ADR-029. Legacy M5/`make_content.py run` cutover was superseded by ADR-031 and deleted in #587; 30 s+ dual-account formal run and human review remain `NOT_RUN`. Retired engine runtimes, adapters and lock files (Manim, Motion Canvas, Huashu Art Motion, Huashu Motion) are additionally removed from the repository and uninstalled on the host per ADR-030 (`CLIP_BACKENDS` = Remotion only); Easel remains workbench reference only.
- **2026-12-31** on branch `feat/video-chain-v2-consolidation` (base `main` @ `f229bd4b`): ADR-026/027/028 recorded — HyperFrames 0.10.84 is the single episode render line (`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`; Remotion templates are component source only, no `remotion render`; Easel retired from rendering and kept as the native loopback workbench via `scripts/easel_workbench.py`); MiniMax subscription `asr-1.0` with a human-signed policy (`scripts/asr_authorize.py`, `asr_policy.py`) replaces the unconditional `ONLINE_ASR_BLOCKED` and `produce-video` routes through `make_content.py run --mode STRICT`; QUALITY-STANDARD corrected (evidence floor by DNA/content type) plus the `contentops.media.aigc_disclosure` manifest; legacy render entries removed (`render_film.py`, `animation_preview.py`, `build_motion_film.py`, code-animation sample driver/packager/split, `huashu_motion.py` CLI and `media/huashu_motion.py`); 207/207 suites enumerated in `config/ci/test-suites.json`. Offline verification only: the 30 s+ live account run, live renders, platform delivery and provider egress remain `NOT_RUN`. Added the V2 (HyperFrames master chain) pipeline; the Easel `assemble.py` adapter stays until the staged M5 compose migration.
- **2027-01-01** (Issue #570: added the deliverable storage adapter layer `src/contentops/storage/`, `scripts/storage_deliver.py` and `config/storage/destinations.json`; post-pack copy only, no publication or production-gate change; live cloud transfers `NOT_RUN`).
- **2026-12-30** (PR #566: added `src/contentops/extensions/`, the read-only OSS modules/CLIs and the default-OFF boundary to the component map; no runtime boundary change; offline only).
- **2026-12-30** (PR #553 consolidated `X-SuperPlay-Strategy` under `strategy/` with linear history and added `tests/test_strategy_sync.py` cross-directory drift gate; runtime module boundaries unchanged, offline checks only).
- **2026-12-29** (PR #496–#498: `contentops.workflow.motion_backend` (`contentops.motion-backend/v1`) is the single M5 motion-backend authority; `scripts/production_gates.py`, `m5_preflight.py` and `m5_motion_stage.py` share its input-digest-bound decision recorded in `receipts/m5-preflight.json`, preflight skips the Huashu probe when motion is disabled, unset or non-Huashu, and the motion stage fails closed on a missing or stale record; Manim adds 5 Pango-vector scenes, `sub_beats` validation and a capability-only TinyTeX probe; offline tests only, real render `NOT_RUN`).
- **2026-12-28** (PR #491 fail-closed boundary hardening in `m5_account_dna`, `rights_gate`, `m5_asset_stage`, `m5_production`; architecture unchanged).
- **2026-12-28** (historical X draft reconciliation guard; architecture unchanged).
- **2026-12-28** (PR #478 / #140-T4 extracted `contentops.workflow.m5_finalize`; behavior unchanged).
- **2026-12-27** — synced with protected `main` @ `118ab6a2`: #441 ASR egress/cost authorization, #442 compose transaction/lock recovery and #438 BGM library stages coexist in the production chain; offline tests only.
- **2026-12-27** — Draft #370 adds opt-in read-only local M5 material advice (`--visual-advice`) to the existing production check; it reuses the S4 chooser and rights validation, leaves the M5 motion planner unchanged, and never grants production readiness or publication.
- **2026-12-27** (Issue #258, `fix/258-ci-skill-baseline`) — No architecture boundary changed; Issue #258 adds `scripts/test_harness.py` for honest SKIP/executed-count suite summaries and classifies `dev_check.py` checks as repo vs host_specific. Worktree-local `.agents/skills` resolves before the read-only host store; no global store write.
- **2026-12-27** (Issue #256 AC2–AC4 runtime safety, based on `main` @ `84d788a5`). Re-checked the Easel engine/host/resolver and M5 preflight changes: the v0.3.0 active tree (`.runtime/easel-v030`) is unchanged and the rollback tree (`.runtime/easel`) is never selected as production; no architecture boundary changed.
- **2026-12-27** (main sync for PR #443: `main` @ `d631ab4e` includes #441 ASR egress/cost authorization and #442 compose lock/recovery alongside the #424 graphic visual-evidence re-cut). Offline only; live platform delivery remains `NOT_RUN`.
- **2026-12-26** (re-cut of #424 on `main` @ `176973ae`; Refs #253 #255 #295; supersedes the remaining #421 graphic clauses). Current graphic briefs that declare `visual_evidence_required` enforce the declared per-image role/origin/ALT/AIGC/rights/placement contract, bind image and rights-document bytes into copy approval and receipts (`visual_binding`), and require a bound receipt before handoff (an unbound local receipt is `RECONCILE_DELIVERY`, never promoted). The Studio preview check normalises Windows newlines; live platform delivery remains `NOT_RUN`.
- **2026-12-26** (Draft PR #376, Refs #294). Easel output with declared looping music is checked for picture/audio span coverage before the adapter copies it or burns subtitles; explicit zero `bgm_volume` is preserved and the receipt carries `bgm_timeline`.
- **2026-12-26** (fix/306-qc-artifact-binding-governed, based on protected main @ 2f5d5987; Issue #306). Technical QC receipts bind the measured video SHA-256; unchanged bytes stay current, same-path replacement or legacy path-only receipts are stale, mutable input or a failed QC process cannot promote an old PASS, and fresh QC on current bytes restores validity. Human review and publication gates remain closed; assembler atomicity is separate (#319).
- **2026-12-26** (#311 offline candidate). The existing M5 route passes the forced flag to supported per-clip adapters; registration and cache hits remain separate.
- **2026-12-26** (`feat/graphic-account-isolation-image-strategy`, based on `main` @ `bf1a62f2`). Adds `src/contentops/platforms/account_profiles.py` for per-account browser profiles and logged-in identity matching; `image_router` loads the skill card, vendored references and compiled directives into prompts and HTML rule checks; `graphic_brief.write_delivery_receipt` separates preview/attempt receipts from verified ones.
- **2026-12-26** (#320 offline ASR boundary, based on `main` @ `2f5d5987`). Narration backcheck no longer starts default online detector transports; missing detector evidence is not a pass, and account-bound automated readiness fails closed. Machine evidence and human approval remain separate.
- **2026-12-24** (graphic-workflow remediation branch, based on `main` @ `63b46a20`). Adds `src/contentops/graphic/image_router.py`, `src/contentops/graphic/browser_runtime.py`, `src/contentops/workflow/creator_grill.py`, `scripts/batch_deliver.py`, and `scripts/draft_attempts.py`; isolates Juejin profile from WeChatSync and keeps legacy bulk/dispatch fail-closed.
- **2026-12-22**, PR #404 (`28e1ef58`). Legacy bulk and dispatch paths preserve gate refusals and block allowed drafts before transport. `graphic_specs` reads `pack_projection` separately from `native_format` and exposes `allowed_accounts`.
- **2026-12-21** (PR #387, `wechat_article` slice). Added `src/contentops/graphic/wechat_theme.py`, `scripts/gzh_brief.py`, `scripts/gzh_deliver.py`, and `scripts/codex_imagegen.py` (over `process_utils.hidden_run(..., input=...)`); `wechat_draft.py` adds inline image CDN rewrite, readback normalization, and dual credential slots. Boundaries and `DRAFT_ONLY` policy unchanged.
- **2026-12-20** — On explicit request, the existing production check calls the S4 chooser against project-local M5 assets and existing rights validation. The M5 motion planner remains independent and unchanged.
- **2026-12-19** — The composition adapter stages and decodes a candidate before same-directory promotion. QC consumers recheck the digest recorded by the producer; paths alone no longer identify an artifact for current QC.
- **2026-12-17** (X local candidate). The experience ledger stores private cases, mechanisms and receipts; the existing post/metric CSVs and confirmed Account DNA remain authoritative. Nothing enables a network or publishing route.
- **2026-12-13** — `media/paid_lease.py` now also owns recovery (`describe_request`, `orphan_requests`, `mark_orphan_ambiguous`, `claim_persisted_result`) and `scripts/paid_lease.py` is its only console; the H3 provider writes the recovery marker before the private task record and transitions the lease before clearing it.
- **2026-12-12** (integration branch). `workflow/x_daily.py` composes the publish/editorial/hotspot modules into the X daily operations service (read-only except `package_post`, `record_publish` and `ingest_metrics`); `platforms/delivery_gate.py` classifies a blocker by the permission it revokes; `routing/router.py` enforces its transition table on writes and rejects a stored state that contradicts its route; `media/asset_execution.py` writes one evidence receipt per beat; and a production video step must run `--mode STRICT`.
- **2026-12-11** (P0 security branch). `media/` now also owns `paid_lease.py`: one durable cross-process reservation per billable MiniMax request (H3, Speech, Image, native T2A), with an OS lock and non-expiring RESERVED/RUNNING/SUCCEEDED/DEFINITELY_NOT_SUBMITTED/AMBIGUOUS state; the H3 HTTP transport refuses `create_task` without a RUNNING lease. Bundle consumption now requires `status: approved`.
- **2026-12-09** — behavioural diff reviewed for this change; unrelated facts in this document unchanged.
- **2026-12-08**. Re-read the X V2.0-R1 diff (experimental cadence, text-first default, short-post review scoping, status compatibility); no unrelated facts in this document changed.
- **2026-11-26**. #219 shared copy and offline graphic paths reviewed; #219 merged on `main` (12f9065d).
- **2026-11-26** (editorial planning slice; previous checkpoints remain historical).
- **2026-11-21**. The M5 orchestrator retains public facades for ASR and subtitles; the implementations are now isolated in `workflow/m5_asr_stage.py` and `workflow/m5_subtitles_stage.py` (#204/#205). All human/production gates remain closed until independently proven.
- **2026-11-14** (X contract update; PR checks determine CI status). X records now declare `post_format=text|image`; post validation and publisher both preserve honest optional media and manual-only handoff. The editorial gate routes by mode (technical/source versus general_interest). Offline feedback never starts platform actions.

> X priority: platform rules/human gates -> registered account DNA -> Strategy X SOP -> scoped experiment.

> What the system is. Where the boundaries are. How components call each other.
> Describes the target architecture after the 2026-11-02 host decision, and
> marks what is verified today. A target section is not a running capability.

## System Boundaries

```mermaid
flowchart TB
    OPC["X-SuperPlay-OPC-Blueprint<br/>Business Source of Truth (separate repo)<br/>Source / Proof / Permission / PD State"]

    subgraph CO["X-SuperPlay-ContentOps (THIS REPO: Executable Production Runtime)"]
        C1["SourceArtifact ingestion + Evidence & Claim binding (M5)"]
        C2["Script → Storyboard + Asset planning & media-use (M4.5 / M5)"]
        C3["Media generation (MiniMax) + Voice synthesis (edge-tts, SAPI)"]
        C4["Video composition (Easel adapter) + Automated QC"]
        C5["Human Review gate (never auto-approved) + Provenance receipts"]
        C1 --> C2 --> C3 --> C4 --> C5
    end

    subgraph EASEL["Easel v0.3.0 (pinned upstream, guarded; v0.2.1 rollback only)"]
        EA1["Executed today: auto-short-video/assemble.py · tts.py (V1)"]
        EA2["Target host surface (not yet running): agent, workbench, 114 skills"]
    end

    GUARD["src/contentops/easel/<br/>Deny-by-default host boundary<br/>127.0.0.1 loopback · read-only allowlist · HOST_BLOCKED"]
    TOOLS["FFmpeg / deterministic tools<br/>Rendering & Media Utilities"]

    OPC --> CO
    CO --> EASEL
    EASEL --> GUARD --> TOOLS
```

## Host Adoption (ADR-016)

The Owner decided on 2026-11-02 to adopt the full Easel system as the
production base, superseding ADR-015 D1. The active pinned runtime is
v0.3.0 (`.runtime/easel-v030`, commit `bb3c8ff`); v0.2.1 / `3fe2d99` is
rollback only. The workbench/agent surface is **target**, not a running
integration.

| Fact | State |
|---|---|
| Pinned upstream | v0.3.0, commit `bb3c8ff`, read-only; v0.2.1 / `3fe2d99` is the rollback tree |
| Host entry point | `scripts/easel_host.py` only |
| Bind | `127.0.0.1`; upstream `0.0.0.0` is not used |
| Methods | `GET`, `HEAD`, `OPTIONS` only |
| Mutations | denied before upstream (publish, login, credentials, settings, env install, delete) |
| Current host status | `HOST_BLOCKED` on this machine until FastAPI/uvicorn are present and a host-security review is recorded |
| What the host does not carry | approval, publication authority, provider spend, account access |

The guard is a policy boundary, not an OS sandbox. A host that is merely
running is not evidence that a content package is approved. See
[ADR-016](adr/ADR-016-easel-host-adoption.md).

## Production Lines

Two lines share the evidence and review machinery, then diverge into their own
production flow. They diverge before the render step: a video script and a graphic
outline are already different objects.

```mermaid
flowchart TB
    subgraph S0["Shared Base (Layer 0)"]
        S1["account positioning → topic → Brief"]
        S2["SourceArtifact + ClaimLedger (permission-aware evidence)"]
        S3["Rights Gate (rights check)"]
        S1 --> S2 --> S3
    end

    subgraph VL["VIDEO LINE (copy-to-video/v1)"]
        V1["script → storyboard → voice / subtitles"]
        V2["compose (Easel v0.3.0) → video QC"]
        V1 --> V2
    end

    subgraph GL["GRAPHIC LINE (copy-to-graphic/v1)"]
        G1["outline / draft → platform adapt"]
        G2["images / cards → layout (HTML/MD) → graphic QC"]
        G1 --> G2
    end

    HR["human review gate → delivery package + receipt"]
    PV["Video (6): douyin · shipinhao · xiaohongshu_video · bilibili · kuaishou* · youtube"]
    PG["Graphic (7): wechat_article · zhihu · csdn · juejin · toutiao · weibo · x"]
    PUB["owner publishes by hand → owner records real URL"]

    S3 --> VL & GL
    V2 & G2 --> HR
    HR --> PV & PG --> PUB
```

Rules:

1. **One evidence layer.** Both lines read the same `SourceArtifact` and `ClaimLedger`.
   A corrected claim invalidates both lines' outputs, not just one.
2. **The video line is `contentops.copy-to-video/v1`.** Its stages (`script → audio →
   storyboard → assets → compose → quality`) are video-specific on purpose and are not
   renamed to look general.
3. **The graphic line does not reuse those stages.** Audio and storyboard have no meaning
   for an article. It runs `contentops.copy-to-graphic/v1`
   (`brief → outline → draft → images → layout → quality → delivery`) and reuses the
   gate's ordering, fingerprint invalidation and human approval rather than forking them.
   Its product moves through three named steps, none of which publishes: a **manual
   package** (`scripts/graphic_package.py`, stops at `AWAITING_MANUAL_REVIEW`), a
   **render/validate** step (`scripts/render_cards.py`, `scripts/render_article.py`, which
   call pinned Easel skills and write receipts that keep `production_ready: false`), and a
   **delivery pack** (`scripts/platform_delivery.py`, `scripts/*_deliver.py`,
   draft-only through a process boundary).
4. **Platform adapters are delivery, not production.** A platform never gets its own
   production engine. See §What ContentOps Does NOT Own.
5. **Shared engine extraction is earned, not assumed.** A common abstraction over the two
   lines is justified only when real duplicated code exists in both.
6. **One Bundle, two handoffs, no shared approval.** `src/contentops/content_kernel/handoff.py`
   validates a Strategy Bundle and writes a form-specific handoff. Both handoffs carry the
   same `bundle_sha256` and source mapping; neither carries `publish_authorized: true`, and
   the graphic package never inherits the video's review.
7. **A coding agent drives through a plan, not a shell.** `src/contentops/easel/driver.py`
   exposes an ordered step list with fixed argv, `READ` / `PRODUCE` / `HUMAN_ONLY`
   authorities, and a receipt per execution. There is no publish, credential or install
   step, and `human-review` is refused when a driver asks for it (ADR-017).
8. **Delivery is packaging, not publishing.** Every runner produces packs and drafts.
   An uploader exit is recorded as an exit (`UPLOADER_EXIT_0`), and only a URL a person
   actually saw is recorded as a URL. No delivery run raises a platform row above
   `PLANNED`, and `video_deliver.py dispatch` requires an operator grant on top of
   `--execute`.

## Branch Layers

The repository is mid-convergence. A component is only "part of the system" if it
is on `main`.

| Layer | Where it lives | Status on `main` |
|---|---|---|
| M5 evidence chain, media, QC, skill router/authorization | `main` (PR #89) | implemented |
| X post gate, growth→editorial gate | `main` (PRs #87, #88) | implemented |
| Account-aware content router, workflow gates, brief/script/design stages | `main` (S1 #93, S2 #95, router #114, S4 #118) | **implemented** — brief→M5 bridge is gate-bound to a human-approved brief |
| Platform registry + Content Bundle intake | `main` (PR #101) | **implemented**; one registry, one Bundle consumer |
| Easel host guard, Bundle handoff, graphic package | `main` (PRs #107, #108) | **implemented offline**; host `HOST_BLOCKED` until dependencies and security review |
| XHS eight-step workflow | `main` verify-only adapter (PR #125) | **verify-only**; rights unresolved, no execution |
| X platform track (migrated records, prompt references, table gate) | `main` (PR #127) | **implemented**; publication stays manual |
| GZH ten-stage vendored workflow | `main` verify-only adapter (PR #121) | **verify-only / rights-blocked**; the vendored tree is not redistributed |

[CONVERGENCE-REQUIREMENTS-2026-11-01.md](CONVERGENCE-REQUIREMENTS-2026-11-01.md)
defines the merge order. A skill that references an unmerged layer is declared
as such in [SKILL-REGISTRY.md](SKILL-REGISTRY.md); it is not presented as
runnable here.

## Component Map

```text
scripts/
├── make_content.py       ← Stable production entry (gate-checked, explicit decisions)
├── render_video_v2.py    ← Unified HyperFrames v2 producer CLI (calls src/contentops/workflow/video_production.py)
├── production_gates.py   ← 8 VIDEO + 6 GRAPHIC_TEXT fail-closed gates
├── bundle_handoff.py     ← Bundle → VIDEO / GRAPHIC_TEXT plan
├── graphic_package.py    ← Manual graphic package (stops at review)
├── render_cards.py       ← HTML cards → PNG + density audit (pinned skill)
├── render_article.py     ← Article HTML validation + preview wrap (pinned skill)
├── video_deliver.py      ← Per-platform video packs; dispatch needs an operator grant
├── graphic_brief.py      ← Delivery brief projection (contentops.graphic-delivery-brief/v1)
├── graphic_daily.py      ← Read-only 7-platform daily planner
├── graphic_operations.py ← Manual publication backfill only
├── bundle_draft.py       ← Bundle draft preparation, not publication
├── graphic_studio.py     ← Offline graphic studio projection
├── gzh_deliver.py        ← wechat_article canonical writer (wechatpy:draft)
├── zhihu_deliver.py      ← zhihu canonical writer (wechatsync:zhihu)
├── juejin_deliver.py     ← juejin canonical writer (playwright:juejin)
├── toutiao_deliver.py    ← toutiao canonical writer (wechatsync:toutiao)
├── csdn_deliver.py       ← csdn canonical writer (wechatsync:csdn)
├── weibo_deliver.py      ← weibo canonical writer (wechatsync:weibo)
├── x_deliver.py          ← X short-post manual package
├── x_longform.py         ← X longform sibling record, manual package
├── platform_delivery.py  ← Offline packs and diagnostics; dispatch is fail-closed
├── graphic_deliver.py    ← Fail-closed legacy bulk entry (DEPRECATED_ENTRY_POINT)
├── wechat_draft.py       ← GZH draft path (DRAFT_ONLY, operator grant)
├── easel_host.py         ← Guarded host status / loopback serve
├── qc_video.py           ← Automated technical + evidence QC
├── resolve_easel.py      ← Single runtime resolver
├── verify_easel_runtime.py ← Content-hash verification
├── doctor.py             ← Environment checker
├── process_utils.py      ← Hidden-window subprocess layer
├── media_use_adapter.py  ← media-use operator CLI
├── media_use_runtime.py  ← approved baseline / install / lock / verify
├── skill_route.py        ← discovery + rights-aware resolution (no execution)
├── skill_execute.py      ← managed execution through a trusted grant
├── platform_matrix.py    ← read-only OSS unified platform matrix
├── dual_draft_view.py    ← read-only OSS local ops / dual-draft-box view
├── diagnostic_bundle.py  ← read-only OSS redacted diagnostic bundle
├── content_breakdown.py  ← read-only OSS offline 3-tier content breakdown
├── gzh_m1_readiness.py   ← read-only OSS GZH M1 readiness preflight
├── easel_handoff_audit.py ← read-only OSS Easel handoff / AGPL audit
├── extensions_status.py  ← read-only OSS Phase 2 default-OFF extension status
├── dev_check.py          ← unified local gate
└── test_basic.py         ← script-level smoke suite

src/contentops/
├── evidence/             ← SourceArtifact, ClaimLedger; diagnostic_bundle.py (redacted OSS bundle)
├── content_kernel/       ← Bundle validation + form-specific handoff
├── easel/                ← Host guard, loopback lifecycle, coding-agent driver; handoff_audit.py (OSS)
├── extensions/           ← Phase 2 default-OFF extension interfaces: policy + 7 ids (no live action)
├── graphic/              ← Manual graphic package + rights-bound images
├── gzh/                  ← GZH runtime; m1_readiness.py (offline OSS preflight)
├── platforms/            ← The one machine-readable platform registry; unified_matrix.py + dual_draft_view.py (read-only OSS)
├── workflow/             ← Video + graphic ordered stages and human gate
├── media/                ← contracts, billing, providers, manifest, validation,
│                           transform, QC canonicalization, rights gate, media-use;
│                           content_breakdown.py (offline OSS 3-tier)
├── skills/               ← authorization, execution gate, grant source
└── golden/               ← Golden identity, evidence locks, review, A/B variants

runtime/
├── easel-pins.json               ← canonical Easel pin registry (the lock is derived)
├── easel.lock.json               ← projection of the active engine
├── easel-runtime.json            ← provenance record
├── media-use-runtime-baseline.json
├── media-use-package-lock.json
└── skill-registry.json           ← declared capabilities (media-use only)

projects/<slug>/
├── project.yaml          ← metadata + source_refs + media_use requests
├── sources/              ← real evidence
├── script/               ← master script, storyboard, claims
├── assets/               ← voice, captions, imported/generated assets
├── work/                 ← intermediate renders (gitignored)
├── final/                ← output MP4s (gitignored)
└── receipts/             ← build, QC, runtime, human-review receipts
```

`workflow/` contains the merged S1/S2 contract and gate plus the graphic
contract. `platforms/`, `content_kernel/`, `routing/` and `graphic/` are on
`main` through PRs #101, #114 and #118. A directory existing is not proof that
its stages are wired.

The read-only OSS CLIs (`platform_matrix.py`, `dual_draft_view.py`,
`diagnostic_bundle.py`, `content_breakdown.py`, `gzh_m1_readiness.py`,
`easel_handoff_audit.py`, `extensions_status.py`) are offline, stdout-only and
also reachable through `scripts/contentops.py`. The seven Phase 2 extension
interfaces in `src/contentops/extensions/` are `default_enabled=false` and
require explicit scoped approval; approving a design never enables them. See
[OSS capability interfaces](OSS-CAPABILITY-INTERFACES.md).

## Pipeline Flow

### Unified HyperFrames v2 master chain (ADR-026/029/031)

```
project.yaml source_refs + account DNA + approved copy (copy_review APPROVED) + signed precopy_research
  → pre-release gates (production-intent with avatar_intro/outro="no"; AVATAR_BOOKENDS_RETIRED otherwise)
  → per-line subscription TTS via MiniMaxMPlanProvider + BillingGuard (DNA voice founder_primary_v1 / speech-2.8-hd, 0.28s pause)
      or explicit `--narration external-audio --narration-audio <path>`
  → exact measured line durations drive plan_scenes scene boundaries (audio-first)
  → policy-authorized asr-1.0 word timestamps (`asr_policy` + `transcribe_words_authorized` + receipts/asr-usage.json)
  → caption_track cues (non-overlapping, native HyperFrames captions track) + reference sidecar assets/captions/default.srt
  → hf_scene_templates (title/annotation/callout + formula_reveal/derivation) / plan_scenes (camera moves + word anchors, DNA palette) → one HyperFrames HTML + GSAP timeline
  → `hyperframes check` gate → pinned HyperFrames 0.10.84 render (controlled adapter)
  → work/ staging candidate → master_chain_qc: two-pass loudnorm + yuv420p/BT.709/+faststart, ebur128 (−14±1 LUFS, TP ≤ −1.5 dBTP), moov<mdat, pre/post full decode & duration, rhythm metrics (suggested, hard_gate:false)
  → m5_transaction.production project lock → atomic promotion to final/<slug>.mp4 → canonical qc_video (qc-report-<slug>.json) + native visual QC (visual-gate.json) + pending human-review.json (engine="hyperframes")
  → receipts/produce-video.json (contentops.produce-video/v2, state=QC_PASSED, production_ready: false, publish_authorized: false)
  → named human-review.json → contentops.py status / video_deliver.py pack
```

Both `scripts/make_content.py run --mode STRICT` (governed entry) and `scripts/render_video_v2.py` (direct CLI) call the single business-layer producer `src/contentops/workflow/video_production.py` over `video_v2_compose.py`. `--preview` writes only under `work/` and never `final/`. Remotion templates are component source only (no `remotion render`), Easel is not called (loopback workbench reference only, ADR-028), and Manim / Motion Canvas / Huashu runtimes are never invoked (`OFF_MAIN_CHAIN_ENGINE` guard; ADR-029). Every render is bound to `config/media/video-master-chain.json` via `master_chain_profile_sha256` in `receipts/compose-v2.json`. The legacy M5/Easel/V1/evidence-package/M4.5/demo routes were deleted in #587 (ADR-031).

The single unified chain ends at `PENDING_FOUNDER_REVIEW` with `production_ready: false`.

## Media Convergence

One `MediaManifest` is the sole asset list. `assets` is the inventory (it may hold
a source and its derived transform); `timeline` selects exactly one active asset
per placement. Composition reads the timeline, never the inventory.

All paths are logical (`project://`, `repo://`) and resolved at use. Absolute
host paths are refused in committed manifests and receipts. QC receipts are
canonicalized (`contentops.qc-canonical/v1`) with an explicit `currency` and
`graded_target`.

## media-use Integration (Issue #57)

`media-use` is a skill in the upstream HyperFrames repository (Apache-2.0). It is
consumed as a **pinned external dependency**, never copied into this repository
(ADR-008).

```
src/contentops/media/media_use_adapter.py  ← only module that knows the skill exists
scripts/media_use_adapter.py               ← operator CLI
   status | doctor | candidates | resolve | adopt | ingest | import | verify
```

Two contract additions make the mapping honest:

- `AssetKind.LICENSED_EXTERNAL` — licensed third-party material. It is not a
  capture and not a model generation, so it is excluded from both
  `EVIDENCE_CAPABLE` and `GENERATED`.
- `MediaModality.AUDIO` — background music and sound effects. It is not
  narration, so it carries no `asset_kind` and can never be evidence.

Imports become `contentops.media-import/v1` sidecars and enter the single
`MediaManifest`. The skill's `.media/manifest.jsonl` is read only to look up a
record; it is never a second asset list.

Default posture is closed: no network, no paid provider, no cross-project reuse,
no forced provider. A trusted host lock must name the approved baseline; a clean
checkout is `BLOCKED / MISSING_RUNTIME` by design.

## Platform Registry and Content Bundle

Two contracts sit between production and delivery. Neither renders, publishes or
spends (ADR-015).

```
config/registry/platforms.json              ← contentops.platform-registry/v1 (data)
src/contentops/platforms/registry.py        ← the only loader and validator
scripts/platforms.py                        ← list | accounts | resolve | check
docs/PLATFORM-INTEGRATION-STATUS.md         ← human-readable mirror, same PR

Strategy Content Bundle (YAML, Strategy-owned)
src/contentops/content_kernel/bundle.py     ← consumption-side validation only
scripts/content_bundle.py                   ← check | summary
```

**The platform registry describes `main`, not the portfolio.** A row says
what code exists here, what it can produce, and what blocks it. `PLANNED` means
no platform code; `INTEGRATED` means code plus offline tests; a non-`PLANNED`
row must carry evidence. Status is a claim about evidence and is never upgraded
because an account exists, a render passed, or a configuration was written.
GitHub is proof infrastructure and is documented instead of registered, because
it has no pipeline, account or publish target to declare.

**The Content Bundle is a plan.** Strategy owns the template, the thesis, the
account treatments, the production lane (`baseline | enhanced | experimental`)
and the execution-profile hint (`default | strict_evidence`). ContentOps checks
that a Bundle is intact before consuming it: identity shape, claim binding for
`direct_evidence`, the four fail-closed invariants, and credential-shaped
fields. It never re-derives a thesis or turns a Bundle into published content.

Ownership across repositories is unchanged: Strategy decides what, ContentOps
owns execution evidence and receipts, platform execution repositories keep their
production authority until a separate approved migration, and commercial truth
stays in OPC.

## Skill Routing and Execution

Three questions stay separate:

| Question | Layer | Who answers |
|---|---|---|
| What exists on this host? | discovery | `skill_route.py --list/--sources/--match` |
| May this be handed to an adapter? | resolution | `skill_route.py --resolve` + `runtime/skill-registry.json` |
| May it actually run? | execution | the adapter, runtime lock verifier, grant gate |

The router never authorizes execution. Every record carries
`execution_authorized: false`. A declaration points at code on `main`; a
skill whose code is not merged is not declared.

## Extension Priority

```
ADAPTER     → wrap external API without modifying upstream
EXTENSION   → add new module in X-SuperPlay-owned space
CUSTOM SKILL → add Easel skill in extensions/ or skills/
UPSTREAM PATCH → modify Easel source (requires patch file + tests)
FORK        → last resort only
```

Current: no fork. No upstream modification. `scripts/assemble_easel.py` was the
former Easel adapter and was deleted in #587 (ADR-031); the Easel workbench
reference (`scripts/easel_workbench.py`, ADR-028) is retained unmodified upstream.

## What ContentOps Does NOT Own

- Business judgment (stays in OPC Blueprint)
- Commercial facts (stays in OPC)
- Platform publishing (stays manual, human-gated)
- Metrics scraping (not implemented)
- Auto-publishing (explicitly out of scope)

Editorial planning V1 (#216): local evidence/peer ledgers, advisory topic scores, cost lanes, native variants, calendar and series plans; research, rights and publication gates unchanged. See [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

#211/#208 candidate: project the existing reviewed VIDEO copy verbatim into GRAPHIC_TEXT; bind one shared copy identity to research/copy digests, Bundle, and claim/evidence references. Assets and review remain independent. Six non-X platform offline exports only, no external drafts, status upgrades or publication; X and Xiaohongshu image excluded. Initial scope is same-repository projects/, identical Bundle, treatment and topic, exact-copy only; merged on `main` via PR #219 (12f9065d); #211/#208 stay open for real dual-format acceptance.
