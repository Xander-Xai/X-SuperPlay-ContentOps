# PRD — X-SuperPlay ContentOps Runtime

[English](PRD.md) | [简体中文](PRD.zh-CN.md)


> Last verified: 2027-01-03. The single HyperFrames v2 chain supports native `1920x1080` horizontal cuts and project-local `custom_scene` HTML/SVG/GSAP injection while keeping `custom_scene` non-evidence-capable (Spec #596, T1 #597).
> Last verified: 2027-01-02. A mechanism breakdown can keep both results visible to show the changed condition and its effect. The FIFO slice adds this option to the existing derivation scene (#556).
> Last verified: 2027-01-01 on branch `feat/unified-video-master-chain` (ADR-031, Spec #582; T4 #586 / T5 #587): the unified HyperFrames 0.10.84 v2 chain (`make_content.py check` → `run --mode STRICT` → `video_deliver.py pack`) is the only episode route; per-line subscription TTS (DNA voice `founder_primary_v1` / `speech-2.8-hd`) or explicit external audio, human-signed `asr_policy` word ASR, receipts `contentops.produce-video/v2` / `qc-report-<slug>.json` / `visual-gate.json` / pending `human-review.json` / reference `assets/captions/default.srt`; H3 bookends retired (`AVATAR_BOOKENDS_RETIRED`); legacy M5/Easel/V1/evidence-package/M4.5/demo routes deleted in #587; publication and human-review boundaries unchanged.
> Last verified: 2027-01-01 on branch `feat/video-chain-v2-consolidation` (ADR-030, Issue #579): video product scope keeps HyperFrames 0.10.84 master chain and Remotion template/clip support; Manim, Motion Canvas and Huashu engine integrations are removed and uninstalled; Easel kept as workbench reference; publication and human-review boundaries unchanged.
> Last verified: 2027-01-01 on branch `feat/574-master-chain-capability` (Spec #574, ADR-029): v2 master-chain product scope now pins capability contract `contentops.video-master-chain/v1` (`master_chain_profile_sha256` in receipts), native `formula_reveal`/`derivation` visual types, director camera moves + word-anchor timing, per-scene caption keyword highlight and official safe area, plus pre-promotion two-pass loudnorm (ebur128-verified −14±1 LUFS, TP ≤ −1.5 dBTP), yuv420p/BT.709/+faststart and staged atomic promotion that preserves prior `final/` on failure. Suggested visual-rhythm thresholds stay advisory (`hard_gate: false`) pending #561 decision. Publication boundary (`production_ready`/`publish_authorized` false, human review mandatory) unchanged; the former ADR-026 D4 staged M5 cutover rule was superseded by ADR-031 and the M5 route deleted in #587; 30 s+ dual-account formal run remains `NOT_RUN`.
> Last verified: 2026-12-31 on branch `feat/video-chain-v2-consolidation` (base `main` @ `f229bd4b`): ADR-026/027/028 recorded — HyperFrames 0.10.84 is the single episode render line (`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`; Remotion templates are component source only, no `remotion render`; Easel retired from rendering and kept as the native loopback workbench via `scripts/easel_workbench.py`); MiniMax subscription `asr-1.0` with a human-signed policy (`scripts/asr_authorize.py`, `asr_policy.py`) replaces the unconditional `ONLINE_ASR_BLOCKED` and `produce-video` routes through `make_content.py run --mode STRICT`; QUALITY-STANDARD corrected (evidence floor by DNA/content type) plus the `contentops.media.aigc_disclosure` manifest; legacy render entries removed (`render_film.py`, `animation_preview.py`, `build_motion_film.py`, code-animation sample driver/packager/split, `huashu_motion.py` CLI and `media/huashu_motion.py`); 207/207 suites enumerated in `config/ci/test-suites.json`. Offline verification only: the 30 s+ live account run, live renders, platform delivery and provider egress remain `NOT_RUN`. Product scope and publication boundary unchanged.
> Last verified: 2027-01-01 (Issue #570: additive deliverable storage module; product scope and publication boundaries unchanged; offline only).
> Last verified: 2026-12-30 (PR #553 merged `X-SuperPlay-Strategy` into `strategy/` and widened `x_growth_contract.py` to both primary X accounts + legacy alias; product scope and publication boundaries unchanged).
> Last verified: 2026-12-29 (PR #496–#498: the effective M5 motion backend is resolved once by `contentops.motion-backend/v1` and bound to a digest of its inputs in `receipts/m5-preflight.json`; explicit `motion:none` stays an immutable human decision and a missing, malformed or stale preflight record blocks rendering before spend; Manim's 5 extra scenes, `sub_beats` and TinyTeX probe are capability-only with real render `NOT_RUN`; product scope and publication boundaries unchanged, offline only).
> Last verified: 2026-12-28 (PR #491 video convergence boundary hardening; product scope unchanged).
> Last verified: 2026-12-28 (historical X draft reconciliation guard; scope unchanged).
> Last verified: 2026-12-28 (PR #478 / #140-T4 internal refactor; product scope unchanged).
> Last verified: 2026-12-27 — synced with protected `main` @ `118ab6a2`: operator BGM library gain remains measured from voice offset zero, compose uses the #442 project transaction lock, and online ASR requires the #441 explicit grant; no provider or publication acceptance claimed.
> Last verified: 2026-12-27 — Draft #370: an authored material has priority; if it cannot substantiate the declared observation, advice blocks instead of silently switching to a diagram. Human judgment and approval remain separate.
> Last verified: 2026-12-27 (Issue #258, `fix/258-ci-skill-baseline`) — Requirements unchanged; Issue #258 makes skipped verification explicit and separates PASS from SKIP, keeps `dev_check` classification honest, and prefers a worktree-local read-only skill store. Host-wide skill sync remains `NOT_RUN`.
> Last verified: 2026-12-27 (Issue #256 AC2–AC4 runtime safety, based on `main` @ `84d788a5`). Requirement state unchanged; `scripts/easel_engine.py` now rewrites `role` with `active`, `easel_host` resolves the active engine tree, path aliases/escapes/overlap and lock mismatch are refused, the media-use lock binds `verb_prefix`, and M5 preflight blocks missing runtimes before compose.
> Last verified: 2026-12-27 (main sync for PR #443: `main` @ `d631ab4e` includes #441 ASR egress/cost authorization and #442 compose lock/recovery alongside the #424 graphic visual-evidence re-cut). Offline only; live platform delivery remains `NOT_RUN`.
> Last verified: 2026-12-26 (Draft PR #376, Refs #294). Only an explicitly declared non-muted looping BGM promises coverage through the picture timeline; a failed span check blocks before captions or final replacement.
> Last verified: 2026-12-26 (fix/306-qc-artifact-binding-governed, based on protected main @ 2f5d5987; Issue #306). Technical QC receipts bind the measured video SHA-256; unchanged bytes stay current, same-path replacement or legacy path-only receipts are stale, mutable input or a failed QC process cannot promote an old PASS, and fresh QC on current bytes restores validity. Human review and publication gates remain closed; assembler atomicity is separate (#319).
> Last verified: 2026-12-26 (#311 offline candidate). A requested supported placement cannot claim re-render success with a cache hit or stale bytes.
> Last verified: 2026-12-26 (`feat/graphic-account-isolation-image-strategy`, based on `main` @ `bf1a62f2`). No requirement state changed; graphic delivery now verifies the logged-in account identity and writes preview/attempt receipts under separate filenames. `DRAFT_ONLY` and manual publication boundaries are unchanged.
> Last verified: 2026-12-26 (#320 offline ASR boundary, based on `main` @ `2f5d5987`). Missing narration detector evidence cannot become a production pass; account-bound automated runs stop without it. No live provider transfer, spend or approval.
> Last verified: 2026-12-24 (graphic-workflow remediation branch, based on `main` @ `63b46a20`). New graphic briefs and daily manifests require `creator-grill` alongside `precopy-research` (co-signable with copy approval); historical signed packages keep prior gate sets. `DRAFT_ONLY` and manual publication boundaries unchanged.
> Last verified: 2026-12-22, PR #404 (`28e1ef58`). Only platform-specific runners handle graphic handoff. X requires manual publication. An account listed in `allowed_accounts` still needs authorization.
>
> Last verified: 2026-12-21 (PR #387, `wechat_article` slice). Requirements unchanged; lands the unified WeChat draft/theme pipeline and dual credential slot routing with `DRAFT_ONLY` preserved.
> Last verified: 2026-12-20 — A named material has priority; if it cannot substantiate the declared observation, advice blocks instead of silently substituting a diagram. Human judgment and approval remain separate.
> Last verified: 2026-12-19 — Video output preservation and digest-bound technical QC cover local delivery integrity, not rights approval, native checks, or owner acceptance.
> Last verified: 2026-12-17 (X local candidate). Independent interaction/learning decisions, evidence-aware private recall and offline cohort feedback implement the X P0 learning contract. Manual publication and real outcome validation remain separate.
> Last verified: 2026-12-13 — P0-07's recovery requirement is met: an orphaned or unknown paid request has a supported, evidence-gated exit and never a silent second create; product scope unchanged.
> Last verified: 2026-12-12 (integration branch) — the M1 X daily-ops slice realizes the manual-only X track operations (status, review, package, URL recording, offline metrics) without adding publication or automatic metric collection; the remaining P0 guards (router transitions and named-human/input-hash approval binding, file-verified media type, per-beat evidence, bookend/motion, STRICT production) close the V1–V10 requirements without changing product scope.
> Last verified: 2026-12-11 (P0 security branch) — requirements unchanged; P0-02/P0-07 close V7 approval gating and V11 duplicate-billing exposure without changing product scope.
> Last verified: 2026-12-09 — behavioural diff reviewed for this change; unrelated facts in this document unchanged.
> Last verified: 2026-12-08. Re-read the X V2.0-R1 diff (experimental cadence, text-first default, short-post review scoping, status compatibility); no unrelated facts in this document changed.
> Last verified: 2026-11-26. #219 shared copy and offline graphic paths reviewed; #219 merged on `main` (12f9065d).
> Last verified: 2026-11-26 (editorial planning slice; previous checkpoints remain historical).
> Last verified: 2026-11-21 against the #204/#205 M5 refactor diffs. The extracted ASR/subtitle stage modules preserve the recorded acceptance semantics; no additional delivered video or publishing capability is claimed.
> Last verified: 2026-11-14 (X original-post scope update). Accepted X behaviors: text-only originals without image or ALT, image originals with verified raster/ALT, and mode-appropriate human quality scoring; all preserve claim provenance, rights and manual-only posting. Local-only feedback never performs platform actions.
> X priority: platform rules/human gates -> registered account DNA -> Strategy X SOP -> scoped experiment.
> A requirement marked implemented has code here; that is not evidence of published work.

## 1. Background

X-SuperPlay operates self-media accounts (douyin/xhs/bilibili) producing evidence-first technical video content from real business work. Previous 5 separate platform repos failed to produce stable output. ContentOps consolidates production into one runtime.

## 2. Problem

- No stable video production pipeline → zero published videos
- Voice quality (edge-tts) sounds mechanical → content rejected
- No cross-repo source ingestion → each repo needs custom work
- No MiniMax subscription integration → purchased plan unused
- Documentation contradicts code → decisions on stale facts

## 3. User

Founder (Xander-Xai) — needs high-quality video from real work with minimum manual effort, traceable evidence, and honest quality gates.

## 4. Jobs-to-be-Done

- Convert any business repo's work into a publishable video
- Convert the same work into a publishable graphic post without redoing the evidence work
- Use MiniMax subscription for voice/image/video generation (when verified)
- Maintain evidence-first integrity (no fabricated claims)
- Produce complete receipts for audit
- Gate on human approval before any publish

## 5. Product Goal

A content production system any Xander-Xai business repo can call to turn real work into
traceable, platform-ready content — through **two production lines that share the
evidence and review machinery, then diverge into their own production flow**:

| Line | Produces | Targets |
|---|---|---|
| **Video** | MP4, cover, title, description, tags | 抖音, 视频号, B站, 小红书 (video only); 快手/YouTube remain separately scoped candidates |
| **Graphic** | Markdown / HTML, native posts/threads/articles, image set as needed, preview | X, 公众号, 知乎, CSDN, 掘金, 今日头条, 微博 |

Both lines share: account positioning, topic selection, `SourceArtifact` evidence,
`ClaimLedger` claims, the rights check, and the same review principles. They diverge
earlier than the render step — a video script and a graphic outline are already different
objects, and a video needs voice, storyboard and composition while a post does not.
Review principles are shared; **each line's artifact is approved separately**.

Content form and delivery target are separate axes; native platform rules remain distinct. Xiaohongshu is video-only in this scope; there is no Xiaohongshu graphic workflow. X graphic work is inside the graphic line, not another production line. Do not split the repository by platform.

**Every platform delivery is manual.** The system stops at a reviewable delivery package
and a receipt; a human publishes and a human records the URL. See §6.

## 6. Non-goals (current phase)

These hold for the dual-track scope in §5 as well. Adding a graphic line does not reopen them.

- Auto-publishing to any platform
- Comment scraping / ROI agent
- Digital human / AI short drama
- Metrics scraping / winner learning
- n8n / OpenClaw total orchestration
- Database / complex FastAPI

A platform row in `config/registry/platforms.json` is **not** integration, and a
Content Bundle is **not** publication. Adding either reopens none of the above
(ADR-015).

### 6.1 Manual delivery receipt (not implemented)

A human publishes and a human records the result. The shape below is reserved so
that later work has a place to write into; no code emits it yet, and no field may
be inferred or defaulted to zero:

```json
{
  "schema": "contentops.manual-delivery/v1",
  "bundle_id": "CB-YYYYMMDD-NNN",
  "platform_id": "douyin",
  "url": null,
  "published_at": null,
  "recorded_by": null,
  "checkpoints": {"T+2H": "unknown", "T+24H": "unknown",
                  "T+72H": "unknown", "T+7D": "unknown"}
}
```

A missing measurement is `"unknown"`, never `0`. A URL without a named recorder
is not a delivery record. This is a placeholder, not a publishing capability.

## 7. Current Baseline

Verified 2027-01-01 on the unified video master chain branch `feat/unified-video-master-chain`
(base `main` @ `84e08bcb`; ADR-031, Spec #582):

- HyperFrames 0.10.84 is the sole episode renderer. The unified v2 producer
  `src/contentops/workflow/video_production.py` is the only full-episode route,
  invoked by `make_content.py check` → `make_content.py run --mode STRICT` and by
  `scripts/render_video_v2.py`, then `video_deliver.py pack`. It writes
  `receipts/produce-video.json` (`contentops.produce-video/v2`),
  `qc-report-<slug>.json`, `visual-gate.json`, a pending `human-review.json` and
  the reference sidecar `assets/captions/default.srt` (captions stay the native
  HyperFrames captions track). Narration is per-line subscription TTS
  (`MiniMaxMPlanProvider`, DNA voice `founder_primary_v1` / `speech-2.8-hd`) or
  explicit `--narration external-audio --narration-audio <path>`; ASR is
  word-level `asr-1.0` under a human-signed `asr_policy` recorded in
  `receipts/asr-usage.json`. H3 avatar bookends are retired
  (`AVATAR_BOOKENDS_RETIRED`).
- The legacy M5/Easel/V1/evidence-package/M4.5/demo episode routes were deleted
  in #587 (ADR-031). Easel v0.3.0 (commit `bb3c8ff`, tree digest and blob counts
  recorded in `runtime/easel-pins.json`) is only the loopback native workbench
  reference (ADR-028); v0.2.1 is the rollback tree. Upstream stays unmodified.
- The Owner adopted the full Easel system as the workbench reference (ADR-016).
  The host is served only through a loopback, read-only guard; host readiness
  depends on the interpreter's installed packages (FastAPI/uvicorn are present
  in the verified workbench venv), not on a machine-wide fact. No host process,
  account or credential was used for production.
- Graphic line: `contentops.copy-to-graphic/v1` and
  `scripts/graphic_package.py` produce a manual package that stops at
  `AWAITING_MANUAL_REVIEW`. It is not an HTML renderer or a platform publisher.
- Media layer implemented: MiniMax speech/image/H3 provider (H3 bookends retired
  from the episode chain), media convergence, media-use adapter, billing/quota
  gates, rights gate.
- Every suite under `tests/test_*.py` is wired into CI. Read the count with
  `python scripts/run_ci_tests.py --verify-coverage` (197 on 2027-01-01).
- Account-aware content router: S1–S4 are on `main` (PRs #93, #95, #114, #118);
  the gate-bound script brief path remains. XHS remains VIDEO-only; GZH
  adapters are on `main` but rights-blocked (Issues #51, #56).
- Voice: the MiniMax subscription voice clone is the production narration path;
  edge-tts (V1) and Windows SAPI (M5) were retired with the deleted routes. The
  30 s+ live dual-account TTS/ASR run remains `NOT_RUN`.
- No delivery receipt in this repository records a real platform URL. Issue #6's
  three real-source films passed Founder review and #6 closed (DEFERRED-WORK
  D-1); per-project `human-review.json` for other runs remains pending, so
  `production_ready` stays `false`.

## 8. Functional Requirements

| ID | Requirement | Status on this branch |
|---|---|---|
| FR-1 | Ingest SourceArtifact from any Xander-Xai business repo | **partial** — M5 ingests repo docs/locks; one GitHub repo adapter is on `main` and the router layer is merged, other repos are not covered |
| FR-2 | Generate master script from evidence (LLM drafts, evidence verifies) | **implemented** for the M5 fixture path; authoring remains editorial |
| FR-3 | Produce structured storyboard with per-shot provenance | **implemented** |
| FR-4 | Generate voice via MiniMax subscription (per-line `MiniMaxMPlanProvider`, DNA voice; fallback: explicit external audio) | **implemented** offline; live 30 s+ TTS `NOT_RUN` |
| FR-5 | Generate images via MiniMax subscription | **implemented**, `PENDING_FOUNDER_REVIEW` |
| FR-6 | Generate video clips via MiniMax subscription (quota-limited) | **implemented** (H3 provider verified; avatar bookends retired from the episode chain via `AVATAR_BOOKENDS_RETIRED`), `PENDING_FOUNDER_REVIEW` |
| FR-7 | Compose final video on the unified HyperFrames v2 master chain | **implemented** through `src/contentops/workflow/video_production.py` (Easel workbench only, ADR-031) |
| FR-8 | Run automated QC (technical + content + factual) | **implemented** technical/evidence; content/fact remain human |
| FR-9 | Gate on human review (100-point scorecard) | **implemented as a gate; never satisfied yet** |
| FR-10 | Emit complete receipts for every run | **implemented** |
| FR-11 | Render graphic cards and GZH article HTML through a pinned validator | **implemented (offline)** — `render_cards.py`, `render_article.py`; receipts keep `production_ready: false` |
| FR-12 | Pack per-platform delivery sets without publishing | **implemented** — `video_deliver.py`, `platform_delivery.py`, `*_deliver.py`; 0 delivery receipts, 0 recorded URLs |
| FR-13 | One gated production entry in front of every producer | **implemented** — `make_content.py` + `production_gates.py` (8 VIDEO / 6 GRAPHIC_TEXT gates) |

## 9. Non-functional Requirements

| ID | Requirement |
|---|---|
| NFR-1 | Windows first-class citizen (paths, PowerShell, UTF-8, FFmpeg) |
| NFR-2 | No secrets in git (test_no_secret_leak) |
| NFR-3 | No PAYG fallback (subscription only) |
| NFR-4 | Idempotent generation (content hash fingerprint) |
| NFR-5 | Quota-aware scheduling (no unlimited retries) |
| NFR-6 | Honest receipts (fallback never reports production_ready) |

## 10. SourceArtifact Contract

See [SOURCE-ARTIFACT-CONTRACT.md](SOURCE-ARTIFACT-CONTRACT.md).

## 11. ContentRun Contract

State machine: SOURCE_CAPTURED → SOURCE_NORMALIZED → EVIDENCE_EXTRACTED → CLAIMS_BOUND → CONTENT_BRIEF_CREATED → MASTER_SCRIPT_CREATED → STORYBOARD_CREATED → ASSET_PLAN_CREATED → MEDIA_ASSETS_READY → VOICE_READY → VIDEO_COMPOSED → TECHNICAL_QC → CONTENT_QC → FACT_QC → HUMAN_REVIEW → PRODUCTION_READY.

## 12. MediaProvider Contract

See [MEDIA-PROVIDER-CONTRACT.md](MEDIA-PROVIDER-CONTRACT.md).

## 13. MiniMax Subscription Requirements

- `billing_mode: subscription`
- `allow_payg: false`
- Capability spike required before implementation (Issue #4)
- Receipts must record quota_before/after
- `MANUAL_ONLY` is a valid status for unsupported modalities

## 14. Easel Integration

- Pinned **v0.3.0** since 2026-11-15 (commit `bb3c8ff`, 1071 baseline blobs + 14 overlay
  files verified); v0.2.1 stays installed as the rollback tree. The pin lives in
  `runtime/easel-pins.json`; `runtime/easel.lock.json` is a projection of its
  `active` engine and code carries no commit literal. `scripts/easel_engine.py`
  moves `active` and records each move in `runtime/easel-engine-switch.json`
- Extension priority: ADAPTER > EXTENSION > CUSTOM SKILL > PATCH > FORK
- No upstream source modification
- Upgrade requires Founder approval + regression suite
- **Executed surface today: six files** — `auto-short-video/scripts/assemble.py`,
  the four card/article scripts (`render_card.py`, `card_audit.py`,
  `validate_gzh_html.py`, `wrap_preview.py`) and `tts.py` (V1 only). The
  agent, gateway, workbench host and browser publishing are available upstream
  and are **not** integrated here. Adopting any of them is a separate decision
  requiring ADR-002 to be superseded (ADR-015 D1); the staged plan is
  [PRD-EASEL-V030-FOUNDATION.md](PRD-EASEL-V030-FOUNDATION.md)

## 15. Quality Standard

See [QUALITY-STANDARD.md](QUALITY-STANDARD.md).

## 16. Human Gates

- Automated QC PASS ≠ Production Ready
- Founder Review with 100-point scorecard
- Hard fails block production_ready
- See [ADR-005](adr/ADR-005-human-approval.md)

## 17. Security

- No API keys, cookies, tokens in git
- `.env.example` has names only
- Receipts must redact secrets
- `docs/ai-provider-selection.md` stays gitignored (business strategy)

## 18. Quota / Resource Model

- Video: max N clips per run, max M per day, max R retries per shot
- Image: baseline 50-70% real, 0-20% AI generated
- Voice: subscription quota tracked in receipt

## 19. Error / Fallback Model

- Provider failure → LocalFallbackProvider
- Fallback recorded in receipt with quality_impact
- Fallback never reports `production_ready: true`
- Quota exhaustion → route to real assets, NOT PAYG

## 20. Acceptance Criteria

See [DEVELOPMENT-PLAN.md](DEVELOPMENT-PLAN.md) milestone exit criteria.

## 21. Rollout

M0 → M1 → M2.0 → M2-M4 → M5 → M6

## 22. Kill / Rollback Conditions

- MiniMax subscription doesn't support programmatic API → MANUAL_ONLY
- 3 consecutive E2E failures → HOLD, root-cause
- Founder Review rejects all outputs → STOP, reassess

Editorial planning V1 (#216): local evidence/peer ledgers, advisory topic scores, cost lanes, native variants, calendar and series plans; research, rights and publication gates unchanged. See [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

#211/#208 candidate: project the existing reviewed VIDEO copy verbatim into GRAPHIC_TEXT; bind one shared copy identity to research/copy digests, Bundle, and claim/evidence references. Assets and review remain independent. Six non-X platform offline exports only, no external drafts, status upgrades or publication; X and Xiaohongshu image excluded. Initial scope is same-repository projects/, identical Bundle, treatment and topic, exact-copy only; merged on `main` via PR #219 (12f9065d); #211/#208 stay open for real dual-format acceptance.
