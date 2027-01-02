# Development Plan

[English](DEVELOPMENT-PLAN.md) | [简体中文](DEVELOPMENT-PLAN.zh-CN.md)

> Milestone-based execution. Every milestone has an exit criterion.
>
> Last verified: 2027-01-03. Spec #596 T1 (#597) lands 16:9 canvas support and fail-closed project-local `custom_scene` injection in the single HyperFrames v2 chain; T2 (#598), T3 (#599), and T4 (#600) follow.
> Last verified: 2027-01-02. The #556 slice implements a two-row comparison within one scene. #199 tracks dual-account real deliverables and named review.
> Last verified: 2027-01-01 on branch `feat/unified-video-master-chain` (ADR-031, Spec #582; T4 #586 / T5 #587): the retired M5 evidence-first chain, Easel adapter, V1, evidence-package and M4.5/demo full-film routes were deleted in #587; the unified HyperFrames 0.10.84 v2 producer (`make_content.py run --mode STRICT` → `src/contentops/workflow/video_production.py`) is the only episode route; no roadmap milestone was added; 30 s+ live runs and human review remain `NOT_RUN`.

> Last verified: 2027-01-01 on branch `feat/video-chain-v2-consolidation` (ADR-030, Issue #579): engine scope converged to HyperFrames 0.10.84 master chain + Remotion (template/clip); Manim, Motion Canvas and Huashu development/integration tracks retired and removed; milestones unchanged otherwise.
> Last verified: 2027-01-01 on branch `feat/574-master-chain-capability` (Spec #574, ADR-029; Refs #550 #556 #561 #251): added `config/media/video-master-chain.json` + `master_chain_profile.py` (`profile_sha256` bound into `compose-v2.json`, `OFF_MAIN_CHAIN_ENGINE` guard, pin checks against `hyperframes_runtime.VERSION` and npm `package.json`); `hf_scene_templates.py` adds `formula_reveal`/`derivation` (Manim recipe semantics, shared anchor untweened, non-overlapping Transform handoff), official safe-area layout and `font_size_px` budgets measured via Pillow `getbbox` + 1.0em CJK floor; `plan_scenes` adds camera moves (max 2 consecutive `push`), optional `caption_track` word anchors (`timing_source=word-anchor`) and per-scene `highlight_terms` on the single captions track (W2 `visibility:hidden` caption bug fixed); `master_chain_qc.py` adds two-pass `linear=true` loudnorm with canonical ebur128 verification (`measure_audio`, target −14±1 LUFS, TP ≤ −1.5 dBTP exact), `yuv420p`/BT.709/`+faststart` (`moov<mdat`) checks, pre/post full decode and duration checks on the exact staged `final/` bytes, and self-written rhythm metrics (`source: suggested`, `hard_gate: false`, `ADVISORY_FAIL` never sets `production_ready`). Local zero-paid 15.1s five-template real render smoke passed (`hyperframes check` `state=OK` with 0 errors in all 7 domains; ebur128 −19.9→−14.0 LUFS, TP −1.8 dBTP; `moov=32 < mdat=17140`; SHA match; captions pixel-verified). Details in `research/v2-master-chain-capability-smoke-2027-01-01.md` and ADR-029. Legacy M5/`make_content.py run` cutover was superseded by ADR-031 and deleted in #587; 30 s+ dual-account formal run and human review remain `NOT_RUN`. Roadmap milestones unchanged.
> Last verified: 2026-12-31 on branch `feat/video-chain-v2-consolidation` (base `main` @ `f229bd4b`): ADR-026/027/028 recorded — HyperFrames 0.10.84 is the single episode render line (`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`; Remotion templates are component source only, no `remotion render`; Easel retired from rendering and kept as the native loopback workbench via `scripts/easel_workbench.py`); MiniMax subscription `asr-1.0` with a human-signed policy (`scripts/asr_authorize.py`, `asr_policy.py`) replaces the unconditional `ONLINE_ASR_BLOCKED` and `produce-video` routes through `make_content.py run --mode STRICT`; QUALITY-STANDARD corrected (evidence floor by DNA/content type) plus the `contentops.media.aigc_disclosure` manifest; legacy render entries removed (`render_film.py`, `animation_preview.py`, `build_motion_film.py`, code-animation sample driver/packager/split, `huashu_motion.py` CLI and `media/huashu_motion.py`); 207/207 suites enumerated in `config/ci/test-suites.json`. Offline verification only: the 30 s+ live account run, live renders, platform delivery and provider egress remain `NOT_RUN`. Roadmap milestones unchanged.
> Last verified: 2027-01-01 (Issue #570: no milestone or roadmap change; additive deliverable storage module; offline only).
> Last verified: 2026-12-30 (PR #553 merged `X-SuperPlay-Strategy` into `strategy/` + `legacy-archive/`; roadmap milestones unchanged, offline verification only).
> Last verified: 2026-12-29 (PR #496–#498: no milestone or roadmap change; #498 binds the single `contentops.motion-backend/v1` authority into M5 preflight and the motion stage, #496 adds 5 Manim scenes, `sub_beats` and a capability-only TinyTeX probe with real render `NOT_RUN`, and #497 adds #255 AC1/AC2/AC5 evidence regressions; offline only).
> Last verified: 2026-12-28 (PR #491 video convergence hardening; offline only, no roadmap change).
> Last verified: 2026-12-28 (X draft source guard salvage; roadmap unchanged).
> Last verified: 2026-12-28 (PR #478 / #140-T4 refactor cleanup; roadmap unchanged).
> Last verified: 2026-12-27 — synced with protected `main` @ `118ab6a2`: #441 ASR egress/cost authorization, #442 compose lock/recovery and #438 BGM library changes are present together; offline tests only.
> Last verified: 2026-12-27 — Draft #370 covers local review of existing material for a declared beat, not automatic shot creation, rendering or host acceptance.
> Last verified: 2026-12-27 (Issue #258, `fix/258-ci-skill-baseline`) — No milestone exit criteria changed; Issue #258 closes the verification/reporting baseline gaps (SKIP separate from PASS, explicit executed counts, dev_check repo vs host_specific classification, local skill-store priority). Host-wide sync is `NOT_RUN`.
> Last verified: 2026-12-27 (Issue #256 AC2–AC4 runtime safety, based on `main` @ `84d788a5`). No milestone status changed; the behavior is recorded in CURRENT-STATE. Synthetic fixtures and mocked verification only.
> Last verified: 2026-12-27 (main sync for PR #443: `main` @ `d631ab4e` includes #441 ASR egress/cost authorization and #442 compose lock/recovery alongside the #424 graphic visual-evidence re-cut). Offline only; live platform delivery remains `NOT_RUN`.
> Last verified: 2026-12-26 (re-cut of #424 on `main` @ `176973ae`; Refs #253 #255 #295; supersedes the remaining #421 graphic clauses). Current graphic briefs that declare `visual_evidence_required` enforce the declared per-image role/origin/ALT/AIGC/rights/placement contract, bind image and rights-document bytes into copy approval and receipts (`visual_binding`), and require a bound receipt before handoff (an unbound local receipt is `RECONCILE_DELIVERY`, never promoted). The Studio preview check normalises Windows newlines; live platform delivery remains `NOT_RUN`.
> Last verified: 2026-12-26 (Draft PR #376, Refs #294). Reject an incomplete declared looping-BGM span in the existing adapter; preserve explicit zero gain; no new mixer.
> Last verified: 2026-12-26 (fix/306-qc-artifact-binding-governed, based on protected main @ 2f5d5987; Issue #306). Technical QC receipts bind the measured video SHA-256; unchanged bytes stay current, same-path replacement or legacy path-only receipts are stale, mutable input or a failed QC process cannot promote an old PASS, and fresh QC on current bytes restores validity. Human review and publication gates remain closed; assembler atomicity is separate (#319).
> Last verified: 2026-12-26 (#311 offline candidate). Scope is #311 selected motion placements only; no new engine, pin update, or other product work.
> Last verified: 2026-12-26 (`feat/graphic-account-isolation-image-strategy`, based on `main` @ `bf1a62f2`). No milestone exit criterion changed; the branch adds graphic account-profile isolation, skill-driven image routing, and receipt separation described in [CURRENT-STATE](CURRENT-STATE.md).
> Last verified: 2026-12-26 (#320 offline ASR boundary, based on `main` @ `2f5d5987`). A future online narration detector needs independently trusted authorization for both audio transfer and provider cost, bound to the current audio, processor, purpose, expiry and cost scope. No new milestone; online operation remains disabled.
> Last verified: 2026-12-24 (graphic-workflow remediation branch, based on `main` @ `63b46a20`). Closure status for WF-01..WF-17 is recorded in [GRAPHIC-WORKFLOW-REMEDIATION-2026-12-24.zh-CN.md](GRAPHIC-WORKFLOW-REMEDIATION-2026-12-24.zh-CN.md); open external actions are extension upgrade (`>= 2.0.11`), bridge token rotation, and live Juejin login/readback.
> Last verified: 2026-12-22 on `main` at `dc1620d5`. The seven-platform account allowlist and delivery entry points are documented in the [platform delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md). Open work is tracked in [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues).
> Last verified: 2026-12-19 — The core output-preservation and byte-bound technical QC candidates are covered locally; native application/host acceptance and on-platform evidence remain separate work.
>
> Earlier verification entries are preserved in the [2026-12-22 development plan snapshot](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/DEVELOPMENT-PLAN.md).
> Last verified: 2026-12-20 — The #292 candidate covers the local choice of an existing material for a declared beat, not automatic shot creation, rendering, or host acceptance.

## Status legend

| Mark | Meaning |
|---|---|
| **DONE** | exit criterion met and evidence exists |
| **PARTIAL** | the mechanism exists; a named exit criterion is not met |
| **ACTIVE** | current work |
| **NOT STARTED** | no implementation |
| **NOT_RUN** | live acceptance evidence is pending |

## Milestones

| Milestone | Description | Status | Evidence / blocker |
|---|---|---|---|
| M0 | Repository canonicalization: docs, runtime facts, governance | **DONE** | `dev_check.py` green; lock and docs checks |
| G0.5 | GitHub and Claude Code development governance | **DONE** | branch protection, PR template, agent rules |
| G0.6 | Upstream watch, bilingual docs, Windows subprocess policy | **DONE** | `check_easel_upstream.py`, `check_i18n.py`, `process_utils.py` |
| M1 | Stabilize the Easel V1 pipeline and golden regression | **PARTIAL** | builds and QC exist; no project carries an APPROVED `human-review.json` |
| M2.0 | MiniMax capability spike | **DONE** | `research/providers/*` (Issue #4) |
| M2-M4 | MiniMax speech / image / H3 integration | **DONE (implemented)** | verified subsets in CURRENT-STATE; `PENDING_FOUNDER_REVIEW` |
| M4.5 | Media convergence: one manifest, one gate vocabulary | **DONE** | 97 tests; `projects/m45-technical-integration` |
| M5 | Evidence-first production chain | **SUPERSEDED (deleted in #587; ADR-031)** | Former entry `scripts/m5_production.py` and its stage modules were physically deleted; the unified HyperFrames 0.10.84 v2 chain (`scripts/make_content.py run --mode STRICT` → `src/contentops/workflow/video_production.py`, receipts `contentops.produce-video/v2`) replaces it |
| Stable production entry | One gated CLI in front of every producer | **DONE** | `scripts/make_content.py` + `scripts/production_gates.py` (#157); 8 VIDEO / 6 GRAPHIC_TEXT fail-closed gates |
| Rendering: cards and GZH article | HTML cards → PNG with a density audit; article HTML validation | **DONE (offline)** | `render_cards.py` (#149), `render_article.py` (#152); receipts keep `production_ready: false` |
| M5-M6 | Cross-repo `SourceArtifact` workflow and production E2E | **DONE (evidence in issue)** | three real-source runs on `main` (#117, #119) pass automated and visual QC; Founder review PASS recorded in #6, closed 2026-11-10. Caveat: the approval lives in the issue, not in an APPROVED `human-review.json` |
| Content router | Account DNA → route → brief → existing pipeline | **DONE** | PRs #114 / #118; 15 hotspot sources opened to both accounts (#157) |
| Delivery layer | Per-platform packs, thumbnails and draft-only handoff | **DONE (packaging)** | `video_deliver.py`, `platform_delivery.py`, `*_deliver.py`; 0 delivery receipts exist |
| Publication | Authorized publication with a recorded URL and operations evidence | **NOT_RUN** | See the [platform delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) for current platform and account acceptance |
| M5 stage split (#140) | Split the orchestrator into stage modules | **SUPERSEDED (deleted in #587; ADR-031)** | The split stage modules were deleted with the retired M5 chain; retained shared primitives (`m5_transaction`, `m5_qc_stage`, `m5_visual_qc_stage`, `m5_review_stage`) live under `src/contentops/workflow/` |
| Convergence | Documentation, skill, branch and pin convergence | **DONE (2026-11-01 plan; steps 3–5 landed later)** | [CONVERGENCE-REQUIREMENTS-2026-11-01.md](CONVERGENCE-REQUIREMENTS-2026-11-01.md); steps 3–5 closed by #114/#118 and #132–#159 |

## Numbering note

"M5" names two different things in this repository:

- **M5 evidence-first production chain** — former evidence-first chain; retired and
  deleted in #587 (ADR-031). The unified HyperFrames v2 chain replaced it.
- **M5-M6 cross-repo SourceArtifact / production E2E** — the original milestone
  plan in Issue #6, now closed with the Founder review recorded.

Read the milestone table above, not the issue number alone, when a document says
"M5".

## Exit criteria

### M1 — pipeline stabilization

- 3 consecutive Easel builds pass, QC passes, runtime verification passes.
- A human-review receipt exists for at least one project.
- Current blocker: the third criterion has never been met. The #6 review is an
  issue comment, not a project receipt, so it does not close this one.

### M2-M4 — provider integration

- Real subscription smoke test passes per modality.
- Receipt records quota before/after as an observed delta.
- Fallback is named in the receipt and never reports production-ready.
- Current blocker: Founder approval, not implementation.

### M5-M6 — production E2E

- 3 different sources → the same ContentRun workflow → 3 final MP4s.
- No repo-specific code.
- Founder review for each.
- Current state: met, with the review recorded in Issue #6 rather than in a
  per-project receipt. Publication remains unauthorized.

### Publication — current acceptance

- Use the [platform delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) §4 for the seven graphic platforms, including authorized accounts, native handoff, actual URLs and operating evidence.

## Historical production milestone sequence

```
M0 → G0.5 → G0.6 → M1 → M2.0 → M2-M4 → M4.5 → M5 → M5-M6 → publication
```

This sequence records the original production milestones. Current platform acceptance is tracked in the platform delivery spec and its linked issues.

## Where to look for current work

1. Platform delivery acceptance and evidence are defined in the [platform delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md).
2. Live tasks and their dispositions are recorded in [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues).

Editorial planning V1 (#216): local evidence/peer ledgers, advisory topic scores, cost lanes, native variants, calendar and series plans; research, rights and publication gates unchanged. See [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

Historical delivery: PR #219 (`12f9065d`) added exact-copy projection of reviewed VIDEO copy to GRAPHIC_TEXT, with shared claim and evidence references and independent media review. Its six-platform export was offline. [#211](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/211) and [#208](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/208) closed on 2026-12-08.
