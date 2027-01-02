# Content Lifecycle Stages

> Canonical stage model for the content lifecycle. It maps each stage to its
> input, output, owner, current implementation state and receipt.
>
> A stage may have no executable code. It then stays a **placeholder** and must
> not emit a success receipt, a publication record or a metric.

> Status: reference — 2026-11-12.

> Last verified: 2027-01-03. The VIDEO production stage supports `1920x1080` horizontal canvas selection and fail-closed project-local `custom_scene` templates while keeping all existing approval, evidence, and delivery receipts unchanged (Spec #596, T1 #597).
> Last verified: 2027-01-02. The VIDEO production stage supports retained comparison rows inside its existing derivation scene. Stage-level approval and delivery continue to use their existing receipts (#556).
> Last verified: 2027-01-01 (ADR-031, Spec #582; T5 #587): the VIDEO `PRODUCTION` stage runs the unified HyperFrames 0.10.84 v2 producer (`scripts/make_content.py check` → `run --mode STRICT` → `scripts/video_deliver.py pack`, `src/contentops/workflow/video_production.py`); receipts `contentops.produce-video/v2`, `qc-report-<slug>.json`, `visual-gate.json`, pending `human-review.json` and reference SRT `assets/captions/default.srt`; the legacy M5/Easel/V1/evidence-package stage modules were deleted; no lifecycle stage added.

> Last verified: 2027-01-01 on branch `feat/video-chain-v2-consolidation` (ADR-030, Issue #579): no lifecycle stage added; M5 motion stage supports Remotion clip plans only (or `motion:none`), M5 preflight and native visual gate no longer require Huashu runtime/film_gate; v2 HyperFrames master chain via `render_video_v2.py`.
> Last verified: 2027-01-01 on branch `feat/574-master-chain-capability` (Spec #574, ADR-029; Refs #550 #556 #561 #251): added `config/media/video-master-chain.json` + `master_chain_profile.py` (`profile_sha256` bound into `compose-v2.json`, `OFF_MAIN_CHAIN_ENGINE` guard, pin checks against `hyperframes_runtime.VERSION` and npm `package.json`); `hf_scene_templates.py` adds `formula_reveal`/`derivation` (Manim recipe semantics, shared anchor untweened, non-overlapping Transform handoff), official safe-area layout and `font_size_px` budgets measured via Pillow `getbbox` + 1.0em CJK floor; `plan_scenes` adds camera moves (max 2 consecutive `push`), optional `caption_track` word anchors (`timing_source=word-anchor`) and per-scene `highlight_terms` on the single captions track (W2 `visibility:hidden` caption bug fixed); `master_chain_qc.py` adds two-pass `linear=true` loudnorm with canonical ebur128 verification (`measure_audio`, target −14±1 LUFS, TP ≤ −1.5 dBTP exact), `yuv420p`/BT.709/`+faststart` (`moov<mdat`) checks, pre/post full decode and duration checks on the exact staged `final/` bytes, and self-written rhythm metrics (`source: suggested`, `hard_gate: false`, `ADVISORY_FAIL` never sets `production_ready`). Local zero-paid 15.1s five-template real render smoke passed (`hyperframes check` `state=OK` with 0 errors in all 7 domains; ebur128 −19.9→−14.0 LUFS, TP −1.8 dBTP; `moov=32 < mdat=17140`; SHA match; captions pixel-verified). Details in `research/v2-master-chain-capability-smoke-2027-01-01.md` and ADR-029. Legacy M5/`make_content.py run` cutover was superseded by ADR-031 and deleted in #587; 30 s+ dual-account formal run and human review remain `NOT_RUN`. Lifecycle stage model and VIDEO `PRODUCTION` gate entry points unchanged; the v2 stage adds pre-promotion delivery hard gates.
> Last verified: 2026-12-31 on branch `feat/video-chain-v2-consolidation` (base `main` @ `f229bd4b`): ADR-026/027/028 recorded — HyperFrames 0.10.84 is the single episode render line (`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`; Remotion templates are component source only, no `remotion render`; Easel retired from rendering and kept as the native loopback workbench via `scripts/easel_workbench.py`); MiniMax subscription `asr-1.0` with a human-signed policy (`scripts/asr_authorize.py`, `asr_policy.py`) replaces the unconditional `ONLINE_ASR_BLOCKED` and `produce-video` routes through `make_content.py run --mode STRICT`; QUALITY-STANDARD corrected (evidence floor by DNA/content type) plus the `contentops.media.aigc_disclosure` manifest; legacy render entries removed (`render_film.py`, `animation_preview.py`, `build_motion_film.py`, code-animation sample driver/packager/split, `huashu_motion.py` CLI and `media/huashu_motion.py`); 207/207 suites enumerated in `config/ci/test-suites.json`. Offline verification only: the 30 s+ live account run, live renders, platform delivery and provider egress remain `NOT_RUN`. No lifecycle stage added; the Video PRODUCTION row keeps the M5 path and notes the v2 master-chain entry.
> Last verified: 2027-01-01 (Issue #570: the delivery stage gains an optional post-pack storage step; lifecycle stages unchanged; offline only).
> Last verified: 2026-12-30 (PR #553 merged `X-SuperPlay-Strategy` into `strategy/`; content lifecycle stages unchanged, offline verification only).
> Last verified: 2026-12-29 (PR #496–#498: no lifecycle stage added; M5 preflight resolves and binds the effective motion backend so the motion stage consumes the same decision and fails closed when the record is missing or stale; Manim's 5 extra scenes, `sub_beats` and TinyTeX probe are capability-only with real render `NOT_RUN`).
> Last verified: 2026-12-28 (PR #491 fail-closed boundary hardening in M5 asset/rights/opt-out checks; lifecycle stages unchanged).
> Last verified: 2026-12-28 (historical X draft reconciliation guard; lifecycle unchanged).
> Last verified: 2026-12-28 (PR #478 / #140-T4 internal `m5_finalize` refactor; lifecycle stages unchanged).
> Last verified: 2026-12-27 — synced with protected `main` @ `118ab6a2`: #442 compose lock/recovery and stale QC/review invalidation sit alongside #438 BGM library stages without adding a new lifecycle stage; offline tests only.
> Last verified: 2026-12-27 — Draft #370's optional storyboard advice consumes current M5 inputs without adding a lifecycle stage, use receipt or human approval.
> Last verified: 2026-12-27 (Issue #258, `fix/258-ci-skill-baseline`) — No lifecycle stage changed; Issue #258 adds honest test/check reporting (SKIP separate from PASS) and read-only worktree-local skill-store priority in the verification baseline. Host-wide sync is `NOT_RUN`.
> Last verified: 2026-12-27 (Issue #256 AC2–AC4 runtime safety, based on `main` @ `84d788a5`). No lifecycle stage changed; M5 preflight now blocks before high-cost stages when required local runtimes are missing.
> Last verified: 2026-12-27 (main sync for PR #443: `main` @ `d631ab4e` includes #441 ASR egress/cost authorization and #442 compose lock/recovery alongside the #424 graphic visual-evidence re-cut). Offline only; live platform delivery remains `NOT_RUN`.
> Last verified: 2026-12-26 (re-cut of #424 on `main` @ `176973ae`; Refs #253 #255 #295; supersedes the remaining #421 graphic clauses). Current graphic briefs that declare `visual_evidence_required` enforce the declared per-image role/origin/ALT/AIGC/rights/placement contract, bind image and rights-document bytes into copy approval and receipts (`visual_binding`), and require a bound receipt before handoff (an unbound local receipt is `RECONCILE_DELIVERY`, never promoted). The Studio preview check normalises Windows newlines; live platform delivery remains `NOT_RUN`.
> Last verified: 2026-12-26 (Draft PR #376, Refs #294). The compose receipt can carry a `bgm_timeline` span check for declared looping BGM without claiming acoustic or human acceptance.
> Last verified: 2026-12-26 (fix/306-qc-artifact-binding-governed, based on protected main @ 2f5d5987; Issue #306). Technical QC receipts bind the measured video SHA-256; unchanged bytes stay current, same-path replacement or legacy path-only receipts are stale, mutable input or a failed QC process cannot promote an old PASS, and fresh QC on current bytes restores validity. Human review and publication gates remain closed; assembler atomicity is separate (#319).
> Last verified: 2026-12-26 (#311 offline candidate). Forced motion remains in the existing render stage; cached, rendered and blocked outcomes are distinct.
> Last verified: 2026-12-26 (`feat/graphic-account-isolation-image-strategy`, based on `main` @ `bf1a62f2`). Stage order is unchanged; graphic delivery resolves per-account browser profiles, checks the logged-in account identity before sending, and writes preview/attempt receipts separately from verified receipts.
> Last verified: 2026-12-26 (#320 offline ASR boundary, based on `main` @ `2f5d5987`). Unavailable ASR is not PASS; missing detector evidence records manual listening and cannot authorize production, publication or audio transfer.
> Last verified: 2026-12-24 (graphic-workflow remediation branch, based on `main` @ `63b46a20`). Adds the `creator_grill` companion gate after `precopy-research` for new briefs/manifests, unified `image_router`, `batch_deliver.py --manifest`, and audited `draft_attempts.py supersede`; stage order and `DRAFT_ONLY` terminal state unchanged.
> Last verified: 2026-12-22, `main` @ `b23c3870`. `PLATFORM_PACKAGING` uses seven `scripts/*_deliver.py` entries, `contentops.graphic-delivery-brief/v1`, and `draft_attempts`. Legacy `graphic_deliver.py` and `platform_delivery.py dispatch` are fail-closed.
>
> Last verified: 2026-12-21 (PR #387, `wechat_article` slice). WeChat `PRODUCTION`/`PLATFORM_PACKAGING` now includes `gzh_brief.py`, `gzh_deliver.py`, `wechat_theme.py`, and dual credential slots in `wechat_draft.py`; stage order and `DRAFT_ONLY` terminal state unchanged.
> Last verified: 2026-12-20 — Optional storyboard review consumes current M5 inputs without creating a lifecycle transition, use receipt or human approval.
> Last verified: 2026-12-19 — composition preserves the prior output until a candidate decodes; QC binds the actual media SHA and leaves approval and publication separate. Stage order is unchanged.
> Last verified: 2026-12-17 (X local candidate). Experience application receipts are private program records, not human approval, actual publication or proof of growth.
> Last verified: 2026-12-13 — billable provider stages now have a supported recovery step (orphan, then evidence-gated reconcile or claim) and never an automatic second create; stage order unchanged.
> Last verified: 2026-12-12 (integration branch) — the ORIGINAL_POST/draft stage now binds a `ContentIntent` and refuses to reuse an approval for a changed topic; a reply draft is advisory and cannot be promoted; each evidence beat claims its own file and writes its own receipt. Stage order unchanged.
> Last verified: 2026-12-11 (P0 security branch) — Bundle must be `approved` before the CONTENT_BUNDLE stage can hand off; billable provider stages now hold a durable paid-request lease. Stage order unchanged.
> Last verified: 2026-12-09 — behavioural diff reviewed for this change; unrelated facts in this document unchanged.
> Last verified: 2026-12-08. Re-read the X V2.0-R1 diff (experimental cadence, text-first default, short-post review scoping, status compatibility); no unrelated facts in this document changed.
> Last verified: 2026-11-26. #219 shared copy and offline graphic paths reviewed; #219 merged on `main` (12f9065d).
> Last verified: 2026-11-26 (editorial planning slice; previous checkpoints remain historical).
> Last verified: 2026-11-21. Rechecked #204/#205 M5 implementation extractions: lifecycle stages, receipts and approval boundaries are unchanged; these are not video acceptance or publication proofs.
> Last verified: 2026-11-14. The X ORIGINAL_POST path now validates explicit text or image format, content-mode review profiles and human-only package handoff; image records require raster+ALT and text records carry neither. No live account growth or platform publication is verified.
> Local feedback remains PARTIAL: manually supplied metrics -> learning brief -> human-approved Topic route; not automated publishing.
Related: [ARCHITECTURE.md](ARCHITECTURE.md), [PRD.md](PRD.md),
[ADR-015](adr/ADR-015-platform-placeholders-and-content-bundle.md),
[ADR-016](adr/ADR-016-easel-host-adoption.md),
[PLATFORM-ADAPTER-CONTRACT.md](PLATFORM-ADAPTER-CONTRACT.md),
[EASEL-CAPABILITY-INVENTORY.md](EASEL-CAPABILITY-INVENTORY.md)

## Branch status (read this first)

The main baseline stated in the older table is historical; this PR updates only the local feedback stages. Every earlier `implemented` claim was verified on `main` (`c1da6dd`), not on a
parallel branch. The router, platform registry, Bundle kernel and graphic package
landed through PRs #101, #114 and #118; rendering, gates and both delivery runners
landed through #141–#157. Rights and the absence of a bound public account, not
code, are what block the platform tracks. Two corrections worth carrying:

- The **XHS runtime adapter was removed on 2026-11-09** with the graphic workflow.
  `src/contentops/xhs/` is empty and `scripts/graphic_workflow.py` names only
  `gzh`, `x` and `video`; the `xiaohongshu_video` registry row and its delivery
  channel remain, and both stay `PLANNED`.
- The **X and GZH adapters verify and never execute**. GZH additionally has a
  renderer, an SDK adapter, a workflow runner and a `DRAFT_ONLY` draft path.

## Position

`ARCHITECTURE.md` owns the system boundaries and the two production lines. This
file owns the **ordered lifecycle** and the **status of each stage**. It does not
redefine a contract; it maps the existing ones.

```text
DISCOVERY → RESEARCH → PRECOPY_RESEARCH → BRIEF → CONTENT_BUNDLE → PRODUCTION
    → QUALITY_REVIEW → PLATFORM_PACKAGING → PUBLISH_HANDOFF
    → METRICS_COLLECTION → ANALYSIS → LEARNING_FEEDBACK
    → back to Strategy
```

`PRODUCTION` splits into two lines, which diverge before the render step:

- **VIDEO**: `script → audio → storyboard → assets → compose → quality`
  (`contentops.copy-to-video/v1`)
- **GRAPHIC_TEXT**: `brief → outline → draft → images → layout → quality → delivery`
  (`contentops.copy-to-graphic/v1`)

Both lines share one upstream gate: `PRECOPY_RESEARCH` must be signed before
`script/master.md` or `02_draft/draft.md` exists
(`contentops.precopy-research/v1`, see
[PRECOPY-RESEARCH.md](PRECOPY-RESEARCH.md)). The research package is bound to
the `ContentIntent` that `DISCOVERY` produced, so the gate proves *which*
topic's evidence was verified — not merely that some research happened.

## Stage status

Status vocabulary: `implemented` (code runs on this branch), `partial` (some
pieces exist), `unmerged` (code on another branch), `planned` (placeholder). A
fact about another branch is stated in the Branch column, never folded into this
one's status.

| Stage | Input | Output | Owner | Status | Adapter / code | Receipt | Blocker |
|---|---|---|---|---|---|---|---|
| `DISCOVERY` | Strategy direction, trends | topic candidates | Strategy + ContentOps | `implemented` | `src/contentops/routing/` (`user_topic_route`, `hotspot_route`), `src/contentops/hotspots/` | route result | hot-list collection needs network and credentials; offline runs are `BLOCKED` |
| `RESEARCH` | topic, sources | `SourceArtifact` set | ContentOps | `partial` | M5 `src/contentops/evidence/`; `x-superplay-source-research` is not declared on `main` | source records | source research still starts from manual `SourceArtifact` input |
| `PRECOPY_RESEARCH` | `ContentIntent`, verified sources | research package + signed receipt | ContentOps + human | `implemented` | `src/contentops/workflow/preresearch.py`, `scripts/preresearch.py` | `receipts/precopy-research.json` | 8th VIDEO / 6th GRAPHIC_TEXT gate; no `--force`; edits after signing report `STALE` |
| `BRIEF` | topic, audience | brief | ContentOps | `implemented` | router `src/contentops/routing/brief.py`; graphic contract `brief` stage | `BRIEF_READY` result | an automation approval is refused by the brief→M5 bridge; a human must approve |
| `CONTENT_BUNDLE` | Strategy Bundle | validated Bundle + digest | Strategy owns; ContentOps consumes | `implemented` (on `main`; PR #101) | `src/contentops/content_kernel/bundle.py`, `scripts/content_bundle.py` | validation result / handoff | Bundle is a plan, never a publication |
| `PRODUCTION` (VIDEO) | Bundle, claims | video master | ContentOps | `implemented` | gated entry `scripts/make_content.py` + `scripts/production_gates.py` (8 VIDEO gates) → unified HyperFrames 0.10.84 v2 producer `src/contentops/workflow/video_production.py` (also called by `scripts/render_video_v2.py`, ADR-031); per-line subscription TTS (`MiniMaxMPlanProvider`) or explicit external audio; ASR = MiniMax `asr-1.0` authorized by a human-signed `asr_policy` (ADR-027); H3 bookends retired (`AVATAR_BOOKENDS_RETIRED`); the legacy M5/Easel/V1/evidence-package routes were deleted in #587 | `produce-video.json` (`contentops.produce-video/v2`), `qc-report-<slug>.json`, `visual-gate.json`, pending `human-review.json`, `compose-v2.json`, `assets/captions/default.srt` | voice quality; human review pending. `--preview` writes only `work/` and is not formal production |
| `PRODUCTION` (GRAPHIC_TEXT) | Bundle, images | manual package, rendered cards, validated article | ContentOps | `implemented` | `src/contentops/graphic/` (package, cards, articles), `scripts/graphic_package.py`, `render_cards.py`, `render_article.py`; 6 GRAPHIC_TEXT gates | `graphic-package.json`, `card-render.json`, `gzh-article.json` | every terminal state is `AWAITING_MANUAL_REVIEW` or `BLOCKED`; a PASS is not an approval |
| `QUALITY_REVIEW` | produced artifacts | QC + human verdict | ContentOps + human | `implemented` | `production_gates.py` preflight, `scripts/qc_video.py`, `qc_visual.py`, ASR backcheck, `src/contentops/media/quality_gate.py`, `workflow/gate.py` | `qc-report.json`, `human-review.json` | human review never auto-approved; no project holds an APPROVED `human-review.json` |
| `PLATFORM_PACKAGING` | reviewed package | per-platform pack + draft | ContentOps | `partial` | `graphic_brief.py` then `gzh/zhihu/juejin/toutiao/csdn/weibo/x_deliver.py` and `x_longform.py`; input `contentops.graphic-delivery-brief/v1` (Weibo also accepts `weibo-post.json`); `draft_attempts` reserves before Playwright. `graphic_deliver.py` and `platform_delivery.py dispatch` are fail-closed | `AWAITING_MANUAL_REVIEW` or draft receipt with `published: false` |
| `PUBLISH_HANDOFF` | draft | real URL + delivery receipt | human | `partial` | human-only: `video_deliver.py record`, `x_post.py --mark-published` (confirmed handle only), `graphic_operations.py` backfill. A draft receipt is not publication | `AWAITING_MANUAL_PUBLISH` | packs exist; **no live platform draft readback is recorded**: 0 publication URLs, 8 of 9 registry rows `PLANNED` |
| `PUBLISH_HANDOFF` | draft | real URL + delivery receipt | human | `partial` | human-only: `video_deliver.py record`, `x_post.py --mark-published`, and the bridge's own URL echo | `AWAITING_MANUAL_PUBLISH` / `REPORTED_PUBLISHED` / `UPLOADER_EXIT_0` | no automatic publication, 0 recorded URLs; an uploader exit is not a published claim |
| `METRICS_COLLECTION` | delivery receipt | metric snapshot | ContentOps | `partial` | `scripts/wechat_metrics.py` (data cube), `scripts/bilibili_metrics.py` (public counters), offline X metric analysis; all operator-gated | metric receipts | no automatic collection; a missing metric is `NONE`, never zero |
| `ANALYSIS` | metric snapshots | findings | ContentOps | `partial` | X organic-growth advisory (`x_organic_growth.py`), offline | advisory JSON | general analysis not implemented |
| `LEARNING_FEEDBACK` | findings | next-cycle guidance | Strategy + human | `partial` | `scripts/x_learning_loop.py` (X) and `scripts/platform_learning_loop.py` (cross-platform, local-only); Strategy handoff document | local `learning/latest.json` / `learning/handoff.json` | operator-reviewed Topic routing exists; Strategy has no automatic writer, and no real cross-platform attribution proof |

## Production profile vs medium

Two independent axes must not be conflated:

| Axis | Values | Owner |
|---|---|---|
| **Medium** (production line) | `VIDEO`, `GRAPHIC_TEXT` | ContentOps |
| **Production profile** (cost / complexity lane) | `baseline`, `enhanced`, `experimental` | Strategy |

A profile is not a medium, and a medium is not a profile. `XHS_EDITORIAL` and
`GZH_EDITORIAL` are local content-type labels that map onto the shared
`GRAPHIC_TEXT` line; they do not create a third production line.

## Contract mapping

| Contract | Owner file |
|---|---|
| `contentops.copy-to-video/v1` | `src/contentops/workflow/contract.py` |
| `contentops.copy-to-graphic/v1` | `src/contentops/workflow/contract.py` |
| `contentops.precopy-research/v1` | `src/contentops/workflow/preresearch.py` |
| `contentops.bundle-handoff/v1` | `src/contentops/content_kernel/handoff.py` |
| `contentops.graphic-package/v1` | `src/contentops/graphic/package.py` |
| `contentops.qc-canonical/v1` | `src/contentops/media/qc_canonical.py` |
| `contentops.platform-registry/v1` | `config/registry/platforms.json` |

## Rules

1. **One stage, one status.** A stage with no code is a placeholder and returns
   no success receipt.
2. **No stage claims a later stage.** A production receipt is not a publication;
   a draft is not a publish; a publish is not a metric.
3. **Human review is never auto-approved.** `production_ready` stays `false`
   until a person writes `human-review.json`.
4. **Metrics are evidence.** Absent metrics are `NONE`, never zero and never a
   price derived from a quota percentage.
5. **The feedback loop belongs to Strategy.** ContentOps reports findings; it
   does not re-derive the thesis or re-choose the platform.
6. **A gate has no `--force`.** `workflow/gate.py` `approve` requires a fresh
   successful `check`, a named reviewer and explicit confirmation.
7. **A hand-entered URL is `REPORTED_PUBLISHED`, not verified evidence** (see
   [PLATFORM-ADAPTER-CONTRACT.md](PLATFORM-ADAPTER-CONTRACT.md)). Only external
   verification produces `VERIFIED_PUBLISHED`.
8. **`PRODUCTION_ACCEPTED` is never automatic.** It requires external
   verification (`VERIFIED_PUBLISHED`), a written human approval, and a complete
   delivery receipt — all three together. `REPORTED_PUBLISHED` alone upgrades
   nothing.
9. **X editorial content production lives in `src/contentops/publish/`** —
   `x_text.py`, `x_image.py` and `x_editorial.py` are the authoring components;
   the X gate is their packaging stage. There is no `copy-to-x` contract and no
   third production engine.
10. **Copy never precedes research.** Before `script/master.md`,
    `02_draft/draft.md` or any copy decision, `PRECOPY_RESEARCH` must be
    `APPROVED`: bind the router's `ContentIntent`, read the relevant project
    files, verify authoritative sources, write an outline, an evidence list and
    a boundary statement, and obtain a named human signature.
    `production_gates.py` and `copy_review.py --approve` both fail closed.
    Changing a research artifact — or re-routing the topic — makes the approval
    `STALE` or `INCOMPLETE`; there is no `--force` and no silent grandfathering.
    See [PRECOPY-RESEARCH.md](PRECOPY-RESEARCH.md).

## Remaining placeholders and non-implemented capabilities

This section describes gaps on `main` as of 2026-11-12. The router, brief,
script, hotspot and platform code is present; it is not an unmerged layer.

- Automatic cross-platform metric collection is not implemented. X and the generic local-only CSV analyzers operate on human-supplied snapshots; human-reviewed topic handoff can start the existing Router but cannot publish.
- The X offline source analysis and cross-platform local-only descriptive Learning Brief are implemented; no automatic cross-platform strategy writer, official acquisition source attribution, or verified performance causal analysis exists.
- The X adapter is manual-only. The GZH adapter verifies and describes an
  external workspace; it does not execute production or publishing. The XHS
  runtime adapter was removed on 2026-11-09 and has no replacement — only its
  registry row and video delivery channel remain. Other platform rows remain
  placeholders in the single platform registry.
- The five `x-superplay-*` skills are not declared as executable capabilities.
  `runtime/content-skill-status.json` records missing referenced paths; this is
  separate from the merged router and stage code.

## Next actions

1. The main-branch Brief-to-M5 path still needs a human copy-review command. A
   fingerprint-bound CLI implementation and regression tests are present in the
   current convergence branch, but are not yet part of `main`.
2. Complete the first real manual delivery, including a verifiable URL and
   manually sourced metric snapshot, before expanding platform automation.
3. Resolve GZH/XHS rights and acceptance independently; a successful workspace
   verification does not grant execution or publication authority.

Editorial planning V1 (#216): local evidence/peer ledgers, advisory topic scores, cost lanes, native variants, calendar and series plans; research, rights and publication gates unchanged. See [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

#211/#208 candidate: project the existing reviewed VIDEO copy verbatim into GRAPHIC_TEXT; bind one shared copy identity to research/copy digests, Bundle, and claim/evidence references. Assets and review remain independent. Six non-X platform offline exports only, no external drafts, status upgrades or publication; X and Xiaohongshu image excluded. Initial scope is same-repository projects/, identical Bundle, treatment and topic, exact-copy only; merged on `main` via PR #219 (12f9065d); #211/#208 stay open for real dual-format acceptance.
