# Test Plan

[English](TEST-PLAN.md) | [简体中文](TEST-PLAN.zh-CN.md)

> Authoritative local verification strategy, suite inventory and CI wiring.
> Last verified: 2027-01-03. `tests/test_video_v2_compose.py` (`CanvasAndCustomSceneTests`, 182/182) covers `resolve_canvas` (`1920x1080` + `1080x1920`), `load_custom_scene_templates` fail-closed security/asset rewriting, and `_render_v2_candidate` 16:9 wiring (Spec #596, T1 #597).
> Last verified: 2027-01-02. The existing `test_video_v2_compose.py` suite covers a fixed FIFO arrival label, separate reveal anchors, and first-row retention. `test_derivation_transform_fades_out_previous_steps_and_keeps_last` covers the default step replacement (#556).
> Last verified: 2027-01-01 on branch `feat/unified-video-master-chain` (ADR-031, Spec #582; T5 #587; post-merge review follow-up PR #589 on `fix/582-final-review-20270101`): removed 11 test suites of the removed M5/Easel/V1/evidence-package routes — 8 pure deletions (`test_v1_narration_source.py`, `test_m5_asr_gate.py`, `test_m5_bundle_handoff.py`, `test_m5_asr_boundary.py`, `test_m5_media_traceability.py`, `test_m5_media_use_workflow.py`, `test_golden_variant_ab.py`, `test_avatar_opt_out_boundary.py`) plus 3 host suites whose retained-primitive cases were migrated into the new suites and whose old files were deleted (`test_m5_evidence.py`, `test_m5_compose_recovery.py`, `test_m5_motion_integration.py`) — and added four suites (`tests/test_evidence_and_media_contracts.py`, `tests/test_video_transaction_and_qc.py`, `tests/test_motion_chain_contracts.py`, `tests/test_video_production.py`); `config/ci/test-suites.json` went from **204** suites (13 pytest + 191 standalone) on `84e08bcb` to **197** suites matching all on-disk `tests/test_*.py` (13 pytest + 184 standalone), i.e. 204 − 11 + 4 = 197. Post-merge review follow-up PR #589 deleted the residual M5 motion/preflight cluster (`m5_motion_stage.py`, `motion_backend.py`, `m5_preflight.py`, `m5_account_dna.py`, `m5_media_use_stage.py`) and trimmed/rewrote tests inside retained suites without changing the manifest (still 197/197); updated per-suite counts below: `test_account_route.py` 14, `test_brief_to_m5.py` 19, `test_easel_runtime_safety.py` 16, `test_m5_pronunciation.py` 3.
> Last verified: 2027-01-01 on branch `feat/video-chain-v2-consolidation` (ADR-030, Issue #579): removed 4 retired-engine suites (`test_manim_integration.py`, `test_manim_extensions.py`, `test_p3_motion_canvas.py`, `test_huashu_runtime_contract.py`); `config/ci/test-suites.json` has 204 suites matching all on-disk `tests/test_*.py`; `test_animation_backend.py` covers `UNSUPPORTED_BACKEND` fail-closed and Remotion-only clip contract.
> Last verified: 2027-01-01 on branch `feat/574-master-chain-capability` (Spec #574, ADR-029): expanded `tests/test_video_v2_compose.py` from 31 to **70** offline/real-ffmpeg checks (still enumerated in the existing 207 CI-registered suites in `config/ci/test-suites.json`; no new suite file added). Added coverage: master-chain profile pins/fingerprint/stale re-check, `OFF_MAIN_CHAIN_ENGINE` guard, native `formula_reveal`/`derivation` templates and non-overlapping Transform handoff, official safe area + CJK-floored Pillow width budgets honoured by templates, word-anchor `caption_track` timing, per-scene caption highlight scoping and `opacity`-only caption visibility regression, deterministic BGM duck schedule, loudnorm argv/JSON parsing, pure-Python MP4 `moov<mdat` offsets, exact −1.5 dBTP ceiling and `0.0` LUFS handling, grayscale/RGB frame metrics and fail-closed `NOT_RUN` visual QC, and two **real-FFmpeg** integration tests (loudnorm + container delivery on synthetic MP4, and full `compose_project_v2` real QC/promotion with only the `hyperframes_render` adapter and `asr_fn` boundary injected; the real-FFmpeg tests carry an explicit `skipUnless(shutil.which('ffmpeg'))` and vendor-GSAP-dependent tests use the existing `_NEEDS_VENDOR_GSAP` skip so CI counts skips honestly). Pre-PR targeted run on Windows: 70/70 OK with vendor gsap installed; separate real-FFmpeg + real-Chrome HyperFrames 0.10.84 smoke recorded in `research/v2-master-chain-capability-smoke-2027-01-01.md`.
> Last verified: 2026-12-31 on branch `feat/video-chain-v2-consolidation` (base `main` @ `f229bd4b`): ADR-026/027/028 recorded — HyperFrames 0.10.84 is the single episode render line (`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`; Remotion templates are component source only, no `remotion render`; Easel retired from rendering and kept as the native loopback workbench via `scripts/easel_workbench.py`); MiniMax subscription `asr-1.0` with a human-signed policy (`scripts/asr_authorize.py`, `asr_policy.py`) replaces the unconditional `ONLINE_ASR_BLOCKED` and `produce-video` routes through `make_content.py run --mode STRICT`; QUALITY-STANDARD corrected (evidence floor by DNA/content type) plus the `contentops.media.aigc_disclosure` manifest; legacy render entries removed (`render_film.py`, `animation_preview.py`, `build_motion_film.py`, code-animation sample driver/packager/split, `huashu_motion.py` CLI and `media/huashu_motion.py`); 207/207 suites enumerated in `config/ci/test-suites.json`. Offline verification only: the 30 s+ live account run, live renders, platform delivery and provider egress remain `NOT_RUN`. Added suites: `test_video_v2_compose.py` (31), `test_asr_minimax.py` (29), `test_aigc_disclosure.py` (8), `test_easel_workbench_cli.py` (7), `test_hyperframes_render.py` (17), `test_huashu_runtime_contract.py` (2); removed `test_motion_build_reliability.py` and `test_code_animation_consistency.py` together with the retired scripts.
> Last verified: 2027-01-01 (Issue #570: added `tests/test_storage_delivery.py` (51 offline checks) and registered it in `config/ci/test-suites.json`; offline only).
> Last verified: 2026-12-30 (PR #566: added the seven OSS suite rows — unified platform matrix 15, GZH M1 readiness 12, Easel handoff audit 7, dual draft view 15, diagnostic bundle 8, content breakdown 11, Phase 2 extensions 12; all CI-wired as standalone suites; offline only).
> Last verified: 2026-12-30 (PR #553 wired `tests/test_strategy_sync.py` into `config/ci/test-suites.json` with parsed-YAML X account parity and `strategy/` checks; `tests/test_x_growth_contract.py` expanded for both primary X accounts; offline only, remote Actions `NOT_RUN` pending Billing & plans).
> Last verified: 2026-12-29 (PR #496 wires `tests/test_manim_extensions.py` (21 offline checks) into CI; PR #497 expands `tests/test_m5_evidence.py` with #255 AC1/AC2/AC5 MOV/PDF/hint/receipt regressions (68 checks, verified locally); PR #498 expands `tests/test_m5_motion_integration.py` and related motion fixtures for the single `contentops.motion-backend/v1` authority and preflight receipt binding; offline only).
> Last verified: 2026-12-28 (PR #491 added 6 boundary regressions in `tests/test_avatar_opt_out_boundary.py`; offline only).
> Last verified: 2026-12-28 (PR #478 / #140-T4 facade seam verified offline; test plan unchanged).
> Last verified: 2026-12-28 (pinned clock in `test_graphic_operations.py` to `STAMP` so CI does not drift past the 7-day metrics window).
> Last verified: 2026-12-27 (Draft PR #470, Refs #463 #251). CI wires `tests/test_bgm_dropout_sfx.py` (37 offline checks): BGM dropout spans and filter expression, duration-preserving chapter transitions, deterministic stdlib procedural SFX, local SFX resolution and `index_audio_library`. Explicit chapter-transition choice: the 80% hard-cut floor applies to every timeline and the archived #238 short-chapter exception is `NOT_APPLIED`; `expected_output_duration_s` is planner arithmetic (`planner_simulation_from_declared_segment_durations`) and `measured_output_duration_s` is `NOT_RUN`. The index consumes the canonical Rights Gate disposition: evidence-only rows stay `EVIDENCE_ONLY`, canonical synthetic/generated rows stay `REJECTED_SYNTHETIC`, pending rows stay `PENDING_HUMAN_REVIEW`, and only media-use-cleared non-synthetic rows become `CLEARED_LOCAL`/usable (a disposition that neither carries `media_use_authorized: True` nor a non-empty `license_id` fails closed as `PENDING_HUMAN_REVIEW`); the shared `index_local_tracks` assessment path is locked for synthetic, generated-licence and evidence-only rows; unindexable rows (no path/file, non-audio suffix, unresolvable or escaping path) are reported in `invalid_rows`/`invalid_count` instead of being dropped silently. Malformed or unreadable manifests fail closed as `INVALID_MANIFEST`; one shared whole-manifest shape validator (`bgm_tracks` rows and `sfx` entries) gives `index_audio_library` and SFX resolution (`resolve_sfx_asset_report`) the same reason for the same file, and a malformed manifest never falls through to a directory or fallback search. Well-typed but unusable manifest `sfx` entries (no file, non-audio suffix, escaping path, missing file) are listed in `rejected_manifest_entries`, not silently skipped; manifest cue keys match case-insensitively. The chapter-xfade chain is computed from unrounded durations so fractional segment lengths still report `duration_preserved`. Tests evaluate planner arithmetic only; ffmpeg acceptance of the emitted dropout `volume` expression and xfade graph, measured runtime output duration, audible/real-render evidence and rights approval remain `NOT_RUN`.
> Last verified: 2026-12-27 — synced with protected `main` @ `118ab6a2`: CI wires `tests/test_m5_asr_boundary.py` (#441), `tests/test_m5_compose_recovery.py` (#442) and `tests/test_bgm_library.py` (#438); the BGM coexistence fixture uses a shorter project name so #442's `run-<run_id>-*` staging stays under `MAX_PATH`. Offline synthetic tests only; no provider egress, real voice/avatar render or platform run.
> Last verified: 2026-12-27 (Refs #291 #367, cue-level pronunciation gate). CI wires `tests/test_m5_pronunciation.py` (7 offline checks): per-cue `anchor`/`reading` rules validated without rewriting narration or captions, listening review binding plan/audio/text/cue timings/reviewer, refusal of non-local providers and unreviewed/ASR audio before work, exact current local reviewed-audio reuse, refusal before asset import/preflight/brief preparation/receipts/cache reuse, and `--check-pronunciation` printing review material with explicit `real_voice_synthesis: "NOT_RUN"` and `real_audio_acceptance: "NOT_RUN"`. Synthetic silence WAVs, temporary projects and fake HUMAN_LISTENING declarations only; no synthesis, provider call, ASR or real listening.
> Last verified: 2026-12-27 (Refs #254 #251, non-interactive H3 avatar confirmation receipt). `tests/test_production_gates.py` is now 65 tests: `AvatarConfirmationReceiptTests` covers valid / absent / malformed / expired / wrong-project / wrong-intent / wrong-provider / wrong-quota receipts through the `make_content.py run` entry (a valid receipt is handed to the producer, absent keeps the fail-closed `ask` default, every invalid receipt blocks with its specific code before the producer), changed intent bytes invalidating a signed receipt, outside-repo full-path binding, and the signer guards; `AvatarConfirmCliTests` covers the offline `avatar_confirm.py sign/check` exit codes, tamper rejection and the `produce_video.py --avatar-confirmation-receipt` flag. `tests/test_m5_motion_integration.py` is now 78 tests: a valid receipt records CONFIRMED non-interactive H3 consent and is passed to build, while expired, malformed or mismatched receipts fail closed before brief preparation or build. Offline fixtures only; no provider call, spend, render or publication.
> Last verified: 2026-12-26 (`feat/437-bgm-library`, Refs #437, reconciled with `main` @ `118ab6a2`). `tests/test_bgm_library.py` is now 34 offline checks with synthetic bytes for the five-track catalog, local id/title matching, rights refusal and `audio_sha256` binding, deterministic selection, project import/conflict, the M5 stage, measured post-narration gain math (18 dB target, silence/invalid refusal, true-peak clamp), re-answer/interactive gate policy, M5 build integration, the effective program window: synthetic calibration tones prove a loud prefix and a short-loop edge keep the 18 dB margin over the looped/truncated placement (independent ffmpeg ebur128 oracle, skipped only when ffmpeg/ffprobe are absent), while an unknown or inconsistent narration window blocks, and native-audio-tail coexistence: the measured library gain is applied unchanged by the #377 local mix, decoded native coverage is verified exactly before ducking with at most one sidechain-compressor grain frame of ffmpeg EOF loss and no padding, the audible native bus keeps no `apad`, a short native bed still fails closed preserving the previous final, and the candidate path refuses replaced library audio whose rights record no longer binds the current bytes; `tests/test_gitignore_evidence_policy.py` is 20 checks and covers every supported audio suffix and rights sidecar under the owned library and project-local output. No real audio, rights clearance, render or publication, and no final-mix auditory claim.
> Last verified: 2026-12-27 (fix/319-compose-lock-and-recovery, based on protected main @ 176973ae; Issue #319). CI wires `tests/test_m5_compose_recovery.py`: real separate-process lock contention, interrupted-compose rollback preserving the prior final SHA-256 and receipts, failed declared post-processing refusal, and stale QC/review non-inheritance. Offline synthetic media only; no provider, real avatar, voice or platform run.
>

> Last verified: 2026-12-27 (Issue #258 AC1–AC4, `fix/258-ci-skill-baseline`, based on `main` @ `d631ab4e`). `scripts/test_harness.py` is the shared standalone-suite runner: skipped checks are counted and printed separately from passed checks, executed counts are explicit, and a suite with any skip (or zero executed / zero declared tests) never prints `All N passed` (zero declared exits 1; all-skipped prints `NOT_RUN` and exits 0). `scripts/dev_check.py` classifies every check as reproducible `repo` or `host_specific`, reports environment-blocked/host sub-checks as SKIP without counting them as passes, and offers `--json`; `scripts/test_basic.py` is wired through the harness. `tests/test_honest_test_reporting.py` (19 checks) covers the harness, `dev_check` classification, the migrated suites and clean doc facts; `tests/test_skill_references.py` (20 checks) covers worktree-local store priority, read-only shared store, env-store labelling, explicit host-scan SKIP and refreshed status metadata. Twenty-three skip-capable suites were migrated to the shared harness, including account DNA, compose lock/recovery, Easel bootstrap guard and Manim integration. Only offline repository checks ran; host-wide multi-repo skill sync is `NOT_RUN`.
> Last verified: 2026-12-27 (main sync for PR #443: `main` @ `d631ab4e` includes #441 ASR egress/cost authorization and #442 compose lock/recovery alongside the #424 graphic visual-evidence re-cut). Offline only; live platform delivery remains `NOT_RUN`.
> Last verified: 2026-12-27 (Issue #256 AC2–AC4 runtime safety, based on `main` @ `84d788a5`). `tests/test_easel_runtime_safety.py` is wired into CI with 19 offline checks: engine switch keeps `active`/`role` coherent and re-derives the lock; the pin registry rejects incoherent roles; the host resolves the active engine tree (not the rollback `.runtime/easel`), refuses alias/overlap trees and lock mismatches, and verifies bytes against the active tree; the resolver rejects symlink/junction aliases, escapes and overlap with another declared engine root; the media-use trusted lock binds `verb_prefix` to the approved baseline before any spawn; M5 preflight blocks missing `qc_visual.py`, missing/unversioned Huashu or missing `film_gate.py`, or a blocked Easel runtime before any high-cost stage; and the v0.3.0 / `bb3c8ff` pin and lock stay unchanged. Synthetic fixtures and mocked verification only; no live render, engine switch or provider call.
> Last verified: 2026-12-26 (re-cut of #424 on `main` @ `176973ae`; Refs #253 #255 #295). CI wires `tests/test_graphic_visual_evidence.py` (visual-evidence contract, copy-approval byte binding, receipt/rendition version binding, CSDN preview CLI) and `tests/test_graphic_adapter_visible_images.py` (visible Markdown selectors keep code examples literal); `tests/test_graphic_studio.py` adds the Windows-newline preview check and `tests/test_unified_graphic_gates.py` adds the unbound visual-receipt `RECONCILE_DELIVERY` guard. Offline only; no account, draft or publish.
> Last verified: 2026-12-27 (424-A formal native draft authority; Refs #424 #253). CI wires `tests/test_batch_authority.py` (49 offline checks): every direct native `--execute` CLI is refused before file/credential reads (`FORMAL_DRAFT_AUTHORITY_REQUIRED`), a copy approval without a named `LOCAL_PREVIEW` handoff cannot reach a transport, a mutated preview is `CURRENT_REVIEWED_ARTIFACT_CHANGED`, the real CSDN adapter runs end to end inside the process-local batch scope with a fake provider (and a second run does not resend), the zhihu/juejin/toutiao/weibo/wechat_article previews are bound to their actual rendition files, an execute-time `--confirmed-by` without the separately pre-recorded `graphic_daily.py draft-confirm` record is `FORMAL_DRAFT_CONFIRMATION_REQUIRED` (a changed reviewer/handle/copy/handoff receipt is `CURRENT_DRAFT_CONFIRMATION_MISMATCH`, re-signing the handoff drops the old confirmation, and `draft-confirm` refuses a stale or non-`LOCAL_PREVIEW` handoff), and a prior UNKNOWN draft attempt blocks any new attempt for the same platform + account across runs (`reconciliation_required`) for the shared attempt ledger, the WeChat bridge path (keyed on reviewed `article.html`, not the per-run CDN upload HTML) and the official-API attempt store until a named human reconciles it (also across the WeChat bridge/official-API channel switch, and a consumed retry that is still UNKNOWN can be reconciled (``draft_attempts.py reconcile ... --url`` for the graphic store, ``--store wechat --media-id`` for the official store, whose CLI output echoes the stored record) or re-authorized by name; a malformed retry authorization or unreadable ledger fails closed, a malformed retry authorization still follows its consumed retry reservation, a no-draft retry is refused once the attempt or consumed retry already recorded a draft, and the WeChat precheck honours a reconciliation recorded on a consumed retry). `tests/test_wcs_bridge_version.py` adds transport scope checks (child never spawned without scope, exact body/cover/title before sync, Node upload CLI refused, internal stdin library) and `tests/test_unified_graphic_gates.py` keeps the regen/upstream revalidation through the internal runtime. Offline only; fake transports, no account, draft or publish.
> Last verified: 2026-12-26 (`fix/421-historical-wechat-routing-20261226`, based on `main` @ `4d6898da`; Refs #253). `tests/test_account_route.py` is now 13 checks: a historical WeChat workspace stays read-only, leaves `account_slug` unset with `NEEDS_INPUT`, and points at `graphic_daily.py` / `graphic_brief.py` / `gzh_deliver.py` instead of vendor commands. `tests/test_platform_registry.py` adds a CLI presentation check: `wechat_article` marks `gzh_deliver.py` primary and `wechat_metrics.py` support using the current registry model without changing other statuses or entries. Offline only; no account, draft or publish.
> Last verified: 2026-12-26 (#312, PR #351). `tests/test_video_platforms.py` covers primary display-stream selection after an attached 1:1 cover and blocks a file with only attached artwork; synthetic metadata fixtures keep the check offline.
> Last verified: 2026-12-26 — Draft #370 adds S4 CLI regression coverage comparing unchanged default gates, screenshot vs diagram, authored conflicts, evidence-only or stale materials, and no file writes.
> Last verified: 2026-12-26 (fix/306-qc-artifact-binding-governed, based on protected main @ 2f5d5987; Issue #306). Technical QC receipts bind the measured video SHA-256; unchanged bytes stay current, same-path replacement or legacy path-only receipts are stale, mutable input or a failed QC process cannot promote an old PASS, and fresh QC on current bytes restores validity. Human review and publication gates remain closed; assembler atomicity is separate (#319).
> Last verified: 2026-12-26 (#311 offline candidate). Check target-only flag, stale/reused refusal, failure restore, sibling bytes and current digest. FFmpeg fixtures do not substitute for Remotion runtime acceptance.
> Last verified: 2026-12-26 (`fix/300-reviewed-video-selection`, PR #334, Refs #300). `tests/test_video_platforms.py` encodes and fully decodes two synthetic clips offline, then checks exact receipt selection across renamed/reordered files, stale or missing outputs, diagnostic-only variants and the named human review; `tests/test_m5_bundle_handoff.py` covers review revocation when the bound video bytes change. No uploader or platform run.
> Last verified: 2026-12-26 (#374 Easel subtitle size override + #431 atomic compose, based on `main` @ `01d89150`). `tests/test_windows_paths.py` is now 8 checks, covering absent/explicit `--sub-size`, authored ASS and pre-render refusals, plus staging/decode/promotion that preserves the prior final on failure.
> Last verified: 2026-12-26 (Draft PR #376, Refs #294, based on `main` @ `01d89150`). `tests/test_windows_paths.py` is now 10 checks: the #374/#431/#364 adapter checks plus the declared looping-BGM span gate, which blocks before the reviewed final is replaced. Real synthetic-media tests cover a short audio tail, late start, missing audio, minor AAC drift, and intentional no-BGM cases; a missing subtitle cannot hide that gate.
> Last verified: 2026-12-26 (Draft PR #377 stacked on #376, Refs #294). `tests/test_windows_paths.py` is now 12 checks: the #374/#431/#364/#376 adapter checks plus two native-tail mix checks that keep real late music and effects over the rendered native bed and refuse a short unpadded bed while preserving the reviewed final. Only the sidechain key may carry `apad`; the audible native bus never does. Output `audio_mix` receipts stay neutral about music.
> Last verified: 2026-12-26 (`fix/video-current-evidence-source-bytes`, PR #365, based on `main` @ `ce963883`). `tests/test_production_gates.py` adds `VideoSourceBytesTests` (valid, stale, missing and unresolved VIDEO source bytes, pinned `sha256`/`bytes` drift reported as stale, case-normalized digests, plus a `make_content.py check` refusal on stale source bytes); the stable production gates suite is 50 tests.
> Last verified: 2026-12-26 (`feat/graphic-account-isolation-image-strategy`, based on `main` @ `bf1a62f2`). CI wires `tests/test_account_profiles.py` and `tests/test_gzh_bridge_channel.py`; the image-router, platform-registry, batch-deliver, daily, operations, copy-review, GZH, Juejin and platform delivery suites are updated for account profiles, receipt destinations, and the self-test route check. Offline pass is not live platform acceptance.
> Last verified: 2026-12-26 (#320 offline ASR boundary, based on `main` @ `2f5d5987`). ASR boundary tests use synthetic audio, fake transports and no credentials; they cover the account-bound default offline/manual gated receipt, instrumented no-audio/key/network public refusal, fake-transport allowed/denied paths and unknown outcomes requiring reconciliation. No live detector call.
> Last verified: 2026-12-26 (#320 explicit online ASR egress/cost authorization, based on `main` @ `176973ae`). `tests/test_m5_asr_boundary.py` is wired into CI with 27 offline checks: a valid grant bound to `(audio_sha256, processor, purpose, expires_at, cost_scope)` allows one stubbed transport call and records the bound receipt with bytes read once and uploaded payload verified; missing/expired/naive/mismatched/exceeded grants fail closed with zero credential reads and zero transport calls; persisted `receipts/asr-usage.json` usage blocks grant replay and keeps `DELIVERED` reconciliation counted while releasing `NOT_DELIVERED`; an `UNKNOWN` transport outcome (including non-OSError `http.client`/adapter exceptions) records a reconciliation-required receipt and blocks blind retry or acceptance until a named reconciliation; default offline/manual behavior is unchanged. No real credential, upload, provider call or human listening.
> Last verified: 2026-12-24 (graphic-workflow remediation branch, based on `main` @ `63b46a20`). CI wires `tests/test_creator_grill.py`, `tests/test_batch_deliver.py`, `tests/test_workflow_review_links.py`, `tests/test_browser_runtime.py`, `tests/test_wcs_bridge_version.py`, `tests/test_draft_attempts_retry.py`, `tests/test_image_router.py`, and `tests/test_unified_graphic_gates.py`. Offline pass is not live platform acceptance.
> Last verified: 2026-12-22, `main` @ `b23c3870`. CI names `tests/test_delivery_brief.py`, `tests/test_bundle_draft.py`, `tests/test_graphic_studio.py`, `tests/test_graphic_daily.py`, `tests/test_graphic_operations.py` and `tests/test_x_longform.py`. Offline pass is not live platform acceptance.
>
> Last verified: 2026-12-21 (PR #387, `wechat_article` slice). Added `tests/test_wechat_theme.py` wired into `.github/workflows/ci.yml` and expanded `tests/test_wechat_draft.py` to 23 checks (dual credential slots, inline CDN rewrite, readback normalization).
> Last verified: 2026-12-20 — The S4 CLI regression compares unchanged default gates, screenshot vs diagram, authored conflicts, evidence-only or stale materials, and no file writes.
> Last verified: 2026-12-19 — Focused regressions cover post-render byte mutation, legacy QC, nonzero QC runner exit with an old PASS, full-decode failure and preserved bytes on promote failure. Local Windows-path arguments do not prove native Windows execution. Offline video delivery CLI tests encode and fully decode two synthetic clips, then verify exact receipt selection despite filename/order changes, stale or missing outputs, a diagnostic-only variant and the independent named human review. No uploader or platform run.
> Last verified: 2026-12-17 (X local candidate). The X learning-loop tests and private experience ledger suite now cover identity diagnostics, scoped retrieval, same-age comparable baselines and refusal to promote on invalid/negative data. Tests use synthetic rows, not operator analytics.
> Last verified: 2026-12-13 — `tests/test_paid_lease_hardening.py` is now 24 checks (was 14): orphan recovery, claim, reconciliation evidence and source, a real child-process crash, a SUCCEEDED-artifact reuse and the CLI exit for a marked RUNNING record. `tests/test_minimax_h3.py` is 115, adding a resumed terminal failure that must end AMBIGUOUS and stay reconcilable. Table counts updated.
> Last verified: 2026-12-12 (integration branch). Two suites are new vs `main` and both are CI-wired: `tests/test_x_daily.py` (15 checks) and `tests/test_paid_lease_hardening.py` (14 checks); several existing suites grew (H3, speech, image, native TTS, M5 evidence, M5 motion, content router, delivery gate, graphic workflow, video platforms, copy-review integrity, agent driver). The inventory table below now lists the two new suites.
> Last verified: 2026-12-11 (P0 security branch). Re-read the P0-07 lease tests added to the existing H3/speech/image/native-TTS suites and the approved-Bundle tests in the M5 handoff suite; no new suite was introduced; unrelated facts unchanged.
> Last verified: 2026-12-09 — behavioural diff reviewed for this change; unrelated facts in this document unchanged.
> Last verified: 2026-12-08. Re-read the X V2.0-R1 diff (experimental cadence, text-first default, short-post review scoping, status compatibility); no unrelated facts in this document changed.
> Last verified: 2026-11-26. #219 shared copy and offline graphic paths reviewed; #219 merged on `main` (12f9065d).
> Last verified: 2026-11-26 (editorial planning slice; previous checkpoints remain historical).
> Last verified: 2026-11-21. Rechecked the #205 subtitle behavior regressions and #206 storyboard extraction against the registered CI suites; no new test suite was introduced and source/media approval boundaries remain unchanged.
> `tests/test_*.py`, and `config/ci/test-suites.json` enumerates every one of them (executed by `.github/workflows/ci.yml` through `scripts/run_ci_tests.py --verify-coverage`).
> The count is not asserted here; read it with `python scripts/run_ci_tests.py --verify-coverage` (197 as of 2027-01-01: 13 pytest + 184 standalone).
> Last verified: 2026-11-14: added focused X regression cases for no-image text READY/package/URL recording, image-mode refusal, profile-specific review thresholds, and fail-closed account config; overall CI result is determined by the PR checks, not this statement.
> X policy: Strategy canonical SOP and registered account DNA; source metrics and publishing still require human verification.

## Risk-based local verification

Choose checks from the behavior and risk affected, not the number of files changed. Prefer static inspection first and the smallest directly relevant existing suite. A test not run is **not** a pass. Do not add tests merely because a task has no directly applicable test; add the smallest regression test only when coverage is demonstrably insufficient and behavior warrants it.

| Level | Scope | Local verification |
|---|---|---|
| **L0 — docs/non-behavioral** | Copy, Markdown, comments, non-behavioral explanations | No business unit, integration or E2E tests. Run only directly relevant docs/link/consistency checks; run `check_i18n.py` when bilingual mirrors change. No `doctor.py`, `qc_video.py` or full `dev_check.py`. |
| **L1 — local low-risk code** | Local bug fix/config logic without public-contract change | Static analysis first; at most one directly relevant existing suite when applicable. If none applies, report the static verification performed and the uncovered runtime behavior. No automatic full suite. |
| **L2 — ordinary feature** | New ordinary interface/component, business logic, non-critical media behavior, Bundle/Router/workflow-local changes | Run relevant existing suites, ordinarily 1–3 targeted test commands. Add only the necessary contract check for a cross-module contract. Do not expand to unrelated areas. |
| **L3 — high-risk** | Human approval/execution authorization; provider billing, quota or live calls; media rights/evidence; credentials/access; CI/security gates/public contracts; pinned Easel runtime/upgrades; data corruption, duplicate spend or publication | Run the unit, contract, integration and regression checks needed to cover the affected risk. Preserve fail-closed gates and human approval. Real paid calls, external writes, renders or human review require their separate authorization. The ordinary test budget does not waive a required safety check. |

### Local commands are conditional

- `python scripts/doctor.py`: environment dependencies, runtime, installation or deployment state only.
- `python scripts/qc_video.py <project>`: actual video artifact or video-QC behavior only; do not run as a generic code check.
- `python scripts/test_basic.py`: relevant script entry point or basic behavior only.
- `python scripts/dev_check.py`: complete local gate when preparing a PR; run once for that purpose, not after every small edit.
- `python scripts/dev_check.py --quick` skips **only** repository policy. It still runs subprocess policy, skill references, docs, i18n, `test_basic.py` and `git diff --check`; it is not a targeted or lightweight relevant-tests mode.
- Run `python scripts/check_repo_policy.py` when repository placement/security policy or CI suite wiring is affected.

## Budget, retries and stop conditions

Plan ordinary development verification to consume roughly 20–30% of task effort; this is a planning guideline, not a safety cap. L0 runs no business tests; L1 ordinarily runs at most one targeted test command; L2 ordinarily runs at most three relevant test commands. L3 is determined by affected risk.

Do not repeat a passed command unless subsequent changes could affect its result. On failure, diagnose first and rerun only checks affected by the repair; no blind retries. Do not expand the test matrix without evidence of a gap. If additional verification exceeds the ordinary budget, state the concrete risk it addresses.

Stop when the request is implemented, required directly relevant checks pass, no blocking defect is known, and no critical risk remains. Do not follow a pass with autonomous test expansion, unrelated refactoring or another broad review. Report unrun tests as unrun, never as passing.

## Local work vs PR/CI

Daily local work uses the L0–L3 selection above. Preparing a PR retains the complete existing local gate (`python scripts/dev_check.py`) and the relevant business regression checks. GitHub Actions remains the authoritative full suite: Ubuntu and Windows test jobs plus repo-policy checks, including receipt-secret checks. Do not disable, remove, weaken or bypass CI, required checks, branch protection or safety gates. A successful local targeted run does not imply the full CI matrix passed.

## How suites run and are wired

Most suites are standalone scripts run as `python tests/test_<name>.py`, for example:

```bash
python tests/test_video_transaction_and_qc.py
python tests/test_media_convergence.py
```

Of the 197 `tests/test_*.py` suites enumerated in `config/ci/test-suites.json`, **13** are pytest-collected (`mode: "pytest"`, executed via `python -m pytest`) and the other **184** are run directly as `python tests/test_<name>.py` (`mode: "standalone"`). `.github/workflows/ci.yml` runs the manifest through `scripts/run_ci_tests.py --verify-coverage`. The pytest-mode suites are `tests/test_account_profiles.py`, `tests/test_batch_authority.py`, `tests/test_batch_deliver.py`, `tests/test_browser_runtime.py`, `tests/test_draft_attempts_retry.py`, `tests/test_graphic_adapter_visible_images.py`, `tests/test_graphic_visual_evidence.py`, `tests/test_gzh_bridge_channel.py`, `tests/test_image_router.py`, `tests/test_unified_graphic_gates.py`, `tests/test_wcs_bridge_version.py`, `tests/test_workflow_review_links.py`, and `tests/test_x_article_sync.py`.

The authoritative current suite list is `config/ci/test-suites.json`; a suite counts as CI-covered only when it is enumerated there and `.github/workflows/ci.yml` runs `scripts/run_ci_tests.py --verify-coverage`. `check_repo_policy.check_test_suites_registered_in_ci` and `scripts/run_ci_tests.py --verify-coverage` catch an unwired or stale suite entry.

## Current inventory

Function counts inside a suite are floors, not totals, because list-driven and unittest-style suites define checks differently.

| Suite | File | Count | CI |
|---|---|---:|---|
| Delivery brief contract | `tests/test_delivery_brief.py` | CI-wired | yes |
| Bundle draft preparation | `tests/test_bundle_draft.py` | CI-wired | yes |
| Graphic studio projection | `tests/test_graphic_studio.py` | CI-wired | yes |
| Seven-platform daily planner | `tests/test_graphic_daily.py` | CI-wired | yes |
| Manual publication backfill | `tests/test_graphic_operations.py` | CI-wired | yes |
| Formal batch draft authority (424-A) | `tests/test_batch_authority.py` | CI-wired | yes |
| X longform sibling record | `tests/test_x_longform.py` | CI-wired | yes |
| Script smoke | `scripts/test_basic.py` | 12 | yes |
| X organic growth + copywriter corpus/draft/metrics contract | `tests/test_x_organic_growth.py` | unittest (includes 11 copywriter checks) | yes |
| Windows subprocess | `tests/test_windows_subprocess.py` | 47 | yes |
| Windows paths | `tests/test_windows_paths.py` | 12 | yes |
| Video transaction lock, rollback and QC (#319/#587) | `tests/test_video_transaction_and_qc.py` | CI-wired | yes |
| M2 speech | `tests/test_minimax_speech.py` | 88 | yes |
| M2.1 voice clone | `tests/test_minimax_voice_clone.py` | 41 | yes |
| M2.2 clone route | `tests/test_minimax_clone_route.py` | 23 | yes |
| M2.2 voucher activation | `tests/test_voucher_activation.py` | 9 | yes |
| Cash activation recovery | `tests/test_cash_activation_recovery.py` | 20 | yes |
| Native T2A adapter | `tests/test_minimax_native_tts.py` | 13 | yes |
| Host-binding audit | `tests/test_host_binding_audit.py` | 9 | yes |
| M3 image | `tests/test_minimax_image.py` | 85 | yes |
| M4 H3 video | `tests/test_minimax_h3.py` | 116 | yes |
| M4.5 media convergence | `tests/test_media_convergence.py` | 97 | yes |
| media-use adapter | `tests/test_media_use_adapter.py` | 56 | yes |
| M4.6 enhanced golden | `tests/test_enhanced_golden.py` | 18 | yes |
| Golden voice assets | `tests/test_golden_voice_assets.py` | 10 | yes |
| Golden clean-checkout rebuild | `tests/test_golden_voice_rebuildability.py` | 6 | yes |
| Locked input reproducibility | `tests/test_locked_input_reproducibility.py` | 10 | yes |
| Source-evidence gitignore | `tests/test_gitignore_evidence_policy.py` | 20 | yes |
| Local-approval gitignore | `tests/test_local_approval_gitignore.py` | 5 | yes |
| Evidence and media contracts (#587) | `tests/test_evidence_and_media_contracts.py` | CI-wired | yes |
| GitHub repository source adapter | `tests/test_repo_source_adapter.py` | 3 | yes |
| Stable production gates | `tests/test_production_gates.py` | 65 | yes |
| Content router | `tests/test_content_router.py` | 63 | yes |
| Hotspot sources | `tests/test_hotspot_sources.py` | 51 | yes |
| Account DNA | `tests/test_account_dna.py` | 37 | yes |
| Account discovery | `tests/test_account_discovery.py` | 23 | yes |
| Script draft | `tests/test_script_draft.py` | 20 | yes |
| Source quality | `tests/test_source_quality.py` | 21 | yes |
| Account route | `tests/test_account_route.py` | 14 | yes |
| X organic growth and copywriter contract | `tests/test_x_organic_growth.py` | unittest (47 test methods; includes 11 copywriter checks) | yes (latest main) |
| X local learning loop | `tests/test_x_learning_loop.py` | unittest, with confirmed/unknown/conflicting identity | yes |
| X private writing experience | `tests/test_x_experience_ledger.py` | unittest, with offline feedback and format boundaries | wired in the candidate |
| X discussion candidate ranking | `tests/test_x_discussion_candidates.py` | 10 | yes (latest main) |
| Cross-platform local learning loop | `tests/test_platform_learning_loop.py` | 12 | yes (latest main) |
| Brief → M5 bridge | `tests/test_brief_to_m5.py` | 19 | yes |
| Real-source duration gate | `tests/test_real_source_duration.py` | 17 | yes |
| Card renderer | `tests/test_render_cards.py` | 19 | yes |
| GZH article renderer | `tests/test_render_articles.py` | 36 | yes |
| GZH runtime adapter | `tests/test_gzh_runtime.py` | 13 | yes |
| ASR transport (SiliconFlow) | `tests/test_asr_siliconflow.py` | 16 | yes |
| WeChat draft | `tests/test_wechat_draft.py` | 15 | yes |
| WeChat metrics | `tests/test_wechat_metrics.py` | 11 | yes |
| SAU login | `tests/test_sau_login.py` | 9 | yes |
| Delivery gate | `tests/test_delivery_gate.py` | 7 | yes |
| Paid-request lease hardening | `tests/test_paid_lease_hardening.py` | 24 | yes |
| X daily ops | `tests/test_x_daily.py` | 15 | yes |
| Video platforms | `tests/test_video_platforms.py` | 30 | yes |
| Platform status sync | `tests/test_platform_status_sync.py` | 9 | yes |
| Workflow contract | `tests/test_workflow_contract.py` | 8 | yes |
| Workflow gate | `tests/test_workflow_gate.py` | 11 | yes |
| Publish backfill | `tests/test_publish_backfill.py` | 13 | yes |
| Governance checks | `tests/test_governance_checks.py` | 16 | yes |
| Governance ledger | `tests/test_governance_ledger.py` | list-driven | yes |
| Motion chain contracts (#587) | `tests/test_motion_chain_contracts.py` | CI-wired | yes |
| M5 pronunciation gate (#291) | `tests/test_m5_pronunciation.py` | 3 | yes |
| Operator BGM library | `tests/test_bgm_library.py` | 34 | yes |
| BGM dropout, chapter xfade, audio library and procedural SFX helpers (#463) | `tests/test_bgm_dropout_sfx.py` | 37 | yes |
| Platform registry | `tests/test_platform_registry.py` | 26 | yes |
| Content Bundle contract | `tests/test_content_bundle_contract.py` | 13 | yes |
| Easel host guard | `tests/test_easel_host_guard.py` | 27 | yes (this worktree) |
| Easel bootstrap rollback guard | `tests/test_easel_bootstrap_guard.py` | 11 | yes (this worktree) |
| Easel runtime safety (switch roles, host tree, path aliases, verb prefix) | `tests/test_easel_runtime_safety.py` | 16 | yes |
| Easel workbench overlay, source provenance and frontend integrity | `tests/test_easel_workbench_overlay.py` | 45 | yes (this worktree) |
| Easel workbench clean rebuild and archive safety | `tests/test_easel_workbench_rebuild.py` | 5 | yes (this worktree) |
| Easel offline task API, scaffold and receipt | `tests/test_easel_offline_task.py` | 18 | yes (this worktree) |
| Bundle two-format handoff | `tests/test_bundle_two_formats.py` | 14 | yes |
| Graphic workflow | `tests/test_graphic_workflow.py` | 14 | yes |
| Coding-agent driver | `tests/test_agent_driver.py` | 29 | yes |
| Skill doctor | `tests/test_skill_doctor.py` | list-driven | yes |
| Skill reference integrity | `tests/test_skill_references.py` | 6 | yes |
| Skill router capabilities | `tests/test_skill_router_capabilities.py` | list-driven | yes |
| Skill execution authorization | `tests/test_skill_execution_authorization.py` | list-driven | yes |
| Managed media-use status | `tests/test_skill_execute_status.py` | list-driven | yes |
| Trusted grant source | `tests/test_trusted_grant_source.py` | list-driven | yes |
| Execution gate | `tests/test_execution_gate.py` | list-driven | yes |
| Pre-copy research gate | `tests/test_precopy_research.py` | 25 | yes |
| Unified platform matrix (#520) | `tests/test_unified_platform_matrix.py` | 15 | yes |
| GZH M1 readiness (#521) | `tests/test_gzh_m1_readiness.py` | 12 | yes |
| Easel handoff audit (#173) | `tests/test_easel_handoff_audit.py` | 7 | yes |
| Dual draft view (#522) | `tests/test_dual_draft_view.py` | 15 | yes |
| Diagnostic bundle (#523) | `tests/test_diagnostic_bundle.py` | 8 | yes |
| Content breakdown (#524) | `tests/test_content_breakdown.py` | 11 | yes |
| Phase 2 extensions (#525) | `tests/test_phase2_extensions.py` | 12 | yes |

The CI workflow also runs policy, docs, i18n, whitespace, subprocess and receipt-secret checks. Media provider suites use fake transports; they do not call a provider. Suites that require `ffmpeg`, `Pillow`, media-use runtime or ignored artifacts may skip locally; inspect availability/skip output. CI installs `Pillow` and ffmpeg and reports availability.

## Adding a suite

1. Add `tests/test_<area>.py` only when a demonstrated coverage gap justifies it; use the repository's standalone-script pattern.
2. Add a manifest entry to `config/ci/test-suites.json` with the exact `mode` (`standalone` or `pytest`) and verify with `python scripts/run_ci_tests.py --verify-coverage`.
3. Update this inventory and `docs/CURRENT-STATE.md` when its verified facts change.
4. Run the new suite and full PR gate when preparing the PR, not after every intermediate edit.

## Planned

- Contract tests for additional cross-repo `SourceArtifact` adapters; the router
  layer and one GitHub adapter are already on `main`.
- A regression suite for the publication path once a real platform URL exists —
  there is nothing to assert against before that.

The inventory above is a floor, not a complete enumeration. At `origin/main`
`7afd0c9d` on 2026-12-08 there are 133 tracked suites and 133 named Python CI
steps. On the `integration/m1-p0-20261212` branch on 2026-12-12 there are 137
tracked suites and 137 named Python CI steps. `git ls-files 'tests/test_*.py'` is
authoritative for the current checkout; a suite that is not named in CI never runs.

Editorial planning V1 (#216): local evidence/peer ledgers, advisory topic scores, cost lanes, native variants, calendar and series plans; research, rights and publication gates unchanged. See [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

#211/#208 candidate: project the existing reviewed VIDEO copy verbatim into GRAPHIC_TEXT; bind one shared copy identity to research/copy digests, Bundle, and claim/evidence references. Assets and review remain independent. Six non-X platform offline exports only, no external drafts, status upgrades or publication; X and Xiaohongshu image excluded. Initial scope is same-repository projects/, identical Bundle, treatment and topic, exact-copy only; merged on `main` via PR #219 (12f9065d); #211/#208 were closed on 2026-12-09 after their offline AC was re-verified, with real dual-format acceptance tracked in #199.

### Video diagnostic regression

`python tests/test_editorial_diagnostics.py` — synthetic same-cohort matching, missing/zero handling, duplicate identities, paid and time-window exclusion, effort and peer baseline. Explicit CI step. No actual account observations are verified.

`python tests/test_editorial_daily.py` — synthetic budget, demand URL classification, route skip, advisory draft review and stale/path refusal. CI-wired; no real editorial acceptance claimed.

`python tests/test_editorial_issue_signals.py` covers synthetic public issue preview, wrong repository/PR/incomplete refusal, selection and deduplication. Live search is not tested by the offline suite.

Existing test_video_metric_intake.py also tests coverage reporting, unknown vs organic, missing/zero and duplicate refusal. Synthetic only.

Existing test_editorial_experiments.py covers preregistered primary/effort guardrail pass, regression and insufficient coverage. No randomized or real account outcome claim.

Existing `tests/test_shared_copy.py` includes native draft review, canonical evidence tamper/staleness and refusal tests; synthetic only. Exact-copy production gate remains unchanged.

Existing `tests/test_editorial_peers.py` now also covers comparable annotated patterns, insufficient alternatives and unknown case refusal. Synthetic only.

Existing test_production_gates.py adds lane preflight refusal before materialization/producer and valid L2 dry-run; no real render or provider spend.

Existing test_editorial_workspace_series.py includes integrated daily panel with no route or CSV mutation.

Existing test_editorial_workspace_series.py covers series cadence gaps, route-receipt distinction and repeated source hints. Synthetic only.

Existing test_shared_copy.py covers reviewed native artifact export, replay, draft/asset tamper refusal and HTML escaping (synthetic fixtures only).

Existing test_editorial_workspace_series.py covers local lifecycle mapping, due windows, scope mismatch and read-only workflow check. Synthetic only.

#215: FI per-video 30–300s, planning default 90s; generated Easel profile digest updated only (historical installed snapshot unchanged); other accounts and approvals preserved. `python tests/test_fi_duration_policy.py` is CI-wired.
