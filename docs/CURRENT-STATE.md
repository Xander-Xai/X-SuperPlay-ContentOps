# Current State

[English](CURRENT-STATE.md) | [简体中文](CURRENT-STATE.zh-CN.md)
> Last verified: 2026-12-29 (remote branch archive-and-delete pass per Owner directive on protected `main` base @ `15d951eb` / `15d951eb8292da5e4f6c1f7bed0e5435db4cebd0`, observed 2026-12-29 +08:00: 25 non-main closed/archived remote branches were first preserved as annotated tags `archive/branch-<slug>-<sha8>` on `origin` (all 25 tag target commits verified byte-identical via `git ls-remote` to the branch tips) and then deleted from `origin` (0 failures). `origin` now holds only `main` and `feat/video-reviewed-platform-chain` (open Draft `#423`, deliberately kept open per Owner decision); this closeout PR adds its own registered branch while open. Also marked `chore/gov-branch-closeout-20261229` (PR #517, merged 2026-12-29T05:52:15Z at `15d951eb`) from stale `active` to `merged`. Registry holds 179 entries before this branch's self-entry (180 after: 1 persistent, 2 active, 131 merged, 16 archived, 30 closed; `closed` and `archived` registry statuses retained by design as historical ledger records with `note` recording the archive tag and remote ref deletion). Open: 1 Draft PR (`#423`) at base plus this closeout PR (`#518`); 19 Issues (19 `ready-for-human`); 0 unregistered remote branches on `origin`. Offline checks only; real-account platform delivery, real render, provider egress and named human acceptance remain `NOT_RUN`.)
> Last verified: 2026-12-29 (branch-registry reconciliation for PRs #511–#516 on protected `main` base @ `115092f4` / `115092f4d2439ace111f162587896d098f8408cd`, observed 2026-12-29 +08:00: `#511` (`feat/423-b1-asr-local`, `a7b4f0db`, merged 2026-12-29T03:16:01Z) already marked merged; `#512` (`feat/423-b2-recording-derivative`, `ade286c2`, merged 2026-12-29T03:52:04Z), `#513` (`fix/311-m5-motion-omitted-tests`, `0f6167d9`, merged 2026-12-29T03:57:15Z), `#514` (`feat/423-b4-hyperframes-import`, `df2b2fac`, merged 2026-12-29T04:26:03Z), `#515` (`fix/wire-remaining-omitted-tests`, `e8efae1d`, merged 2026-12-29T04:58:10Z), and `#516` (`feat/423-b3-stock-selection`, `115092f4`, merged 2026-12-29T05:13:52Z) corrected from `active` to `merged` (all five remote branches absent from `origin`). Registry holds 179 entries once this branch's self-entry is included (1 persistent, 2 active [`feat/video-reviewed-platform-chain` for Draft #423 and `chore/gov-branch-closeout-20261229` for #517], 130 merged, 16 archived, 30 closed). Two archived entries (`docs/199-project-state-closeout`, `feat/208-shared-graphic-workflow`) have no branch-name ref on `origin`; their archived commits remain reachable on `origin/refactor/p0-dna-multi-engine` and local branches. Closed PR branches (#424, #481–#490, #502, etc.) keep their remote refs on `origin` per deliberate preservation. Open: 1 Draft PR (`#423`) at base plus this closeout PR (`#518`) (`#517`); 19 Issues (all `ready-for-human`); 0 unregistered remote branches on `origin`. Offline checks only; real-account platform delivery, real render, provider egress and named human acceptance remain `NOT_RUN`.)
> Last verified: 2026-12-29 (PRs #507–#509 closeout on protected `main` @ `4ce78736` / `4ce7873674b18e232bbe495fb86abcf1155524c8`, observed 2026-12-29 +08:00: #507 (`chore/gov-closeout-506`, `e2eba40b`, merged 2026-12-28T18:56:50Z) marked #506 merged and retired #383; #508 (`fix/254-ac4-design-router-fail-closed`, `27ba33b6`, merged 2026-12-28T19:37:04Z) delivered Issue #254 AC4 fail-closed approval via `handoff.check`, Issue #254 closed; #509 (`docs/255-boundary-closeout`, `4ce78736`, merged 2026-12-28T19:50:15Z) recorded Issue #255 boundary decisions (AC3 v1 union, AC5 append-only archive, `.pdf` discover-then-refuse sentinel), Issue #255 closed. Registry now holds 171 entries (1 persistent, 1 active, 123 merged, 16 archived, 30 closed). Open: 1 Draft PR (`#423`), 19 Issues (all `ready-for-human`); 0 unregistered remote branches on `origin`. Offline checks only; real-account platform delivery, real render, provider egress and named human acceptance remain `NOT_RUN`.)
> Last verified: 2026-12-29 (PR #506 & #383 registry closeout on protected `main` @ `a00db0cc` / `a00db0ccc0be98a89729bbe0522dc38ccda30a07`, observed 2026-12-29 +08:00: PR `#506` (`chore/gov-closeout-500-505`) merged 2026-12-28T18:15:31Z at `a00db0cc`, remote branch absent from `origin`; merged remote-absent entry `#383` (`docs/contentops-rollout-governance`, `d5aff126`, merged 2026-12-21T07:39:36Z) retired from `config/governance/branch-registry.json` per AGENTS.md §10 (0 retire-due at `2027-01-05`). Registry now holds 168 entries (1 persistent, 1 active, 120 merged, 16 archived, 30 closed). Open: 1 Draft PR (`#423`), 21 Issues; 0 unregistered remote branches on `origin`. Real-world platform delivery, real render, provider egress and named human acceptance remain `NOT_RUN`.)
> Last verified: 2026-12-29 (PRs #500–#505 closeout on protected `main` @ `5b6624f0` / `5b6624f0a87a70c2c0ee5c7c49dda1e0f13ea9dc`, observed 2026-12-29 +08:00: #504 (`bcb25b55`) merged `docs/sync-2026-12-29`; #500 (`618ba6d3`) merged `test/254-ac2-isolate-tamper-cases` (test-only #254 regression isolation); #501 (`ee2423da`) merged `fix/462-manim-timing-fidelity` (offline tests only, real Manim/LaTeX render `NOT_RUN`); #503 (`76bc3d6b`) merged `refactor/254-ac3-single-transition-helper` (#254 AC3 single ContentRouter transition helper); #505 (`5b6624f0`) merged `feat/255-ac2-hint-wiring` (#255 AC2 explicit beat asset hint with zero-scan fallback). #502 closed at 2026-12-28T17:02:31Z as superseded by #504 (`bcb25b55`), remote ref preserved on `origin`. Open: 1 Draft PR (`#423`), 21 Issues (`#254`/`#255` remain open for Owner decisions; 19 `ready-for-human`); 0 unregistered remote branches on `origin`. Offline checks only; real-account platform delivery, real voice/avatar/Manim renders, provider egress and named human review remain `NOT_RUN`.)
> Last verified: 2026-12-29 (PRs #496–#499 merged on `main` @ `f5915c00` / `f5915c00c7394d24f3a809b5e729babb23d5b944`: #499 (`c6af4ddd`) reconciled the branch registry; #497 (`92adc7d0`) added #255 AC1/AC2/AC5 evidence regressions in `tests/test_m5_evidence.py`; #496 (`ba9c613d`) added 5 Manim scenes (`formula_derivation`, `formula_focus`, `cycle_graph`, `algorithm_diagram`, `math_graph`), `sub_beats` planning/validation and a capability-only TinyTeX probe, with real Manim/LaTeX render `NOT_RUN` (Issue #462 closed); #498 (`f5915c00`) made `contentops.motion-backend/v1` the single M5 motion-backend authority bound into `receipts/m5-preflight.json` and consumed by `m5_motion_stage`. Offline checks only; real-account platform delivery, real voice/avatar/Manim renders, provider egress and named human review remain `NOT_RUN`.)
> Last verified: 2026-12-28 (PR #492 live GitHub reconciliation on protected `main` @ `c124264b` / `c124264b9903a01e1bdb614d89bd22f545378ae5`, observed 2026-12-28T20:52:00+08:00 / 2026-12-28T12:52:00Z: 22 open Issues [3 `ready-for-agent`, 19 `ready-for-human`], 2 open PRs [`#423` Draft retained for unique `stock_selection.py`/`recording_derivative.py`, `#492` Open self], 27 remote branches on `origin`). Wave merged onto `main`: `#493` (`bb49d03b`), `#473` (`595a075f`), `#480` (`b2d3eb9c`), `#478` (`475444ec`), `#494` (`a0a9cc6f`), `#491` (`c68d6d9c`), `#495` (`c9802dc6`), `#475` (`27ac417b`), `#474` (`1d4bab3f`), `#477` (`c124264b`). Closed as superseded (remote refs preserved): `#424` (salvaged via `#494`) and `#481`–`#490` (consolidated into `#491`). `config/governance/branch-registry.json` now holds 158 entries (1 persistent, 2 active, 110 merged, 16 archived, 29 closed; 0 missing, 0 orphan active). Issue `#464` was reopened after Draft ADR-023 merged so the `ready-for-human` compositor decision stays explicit. Offline checks only; real-account platform delivery, real voice/avatar renders, provider egress and named human review remain `NOT_RUN`.
> Last verified: 2026-12-28 (Issue #461 / #140-T5: extracted `contentops.workflow.m5_pipeline`, `scripts/m5_production.py` 1147→635 lines; base `main` @ `a0a9cc6f`; offline tests only, live acceptance remains `NOT_RUN`).
> Last verified: 2026-12-27 (PR #455 governance snapshot on protected `main` @ `f9382b43`, observed 2026-12-27T04:23:29+08:00 / 2026-12-26T20:23:29Z: 29 open Issues, 7 open PRs). PR `#466` merged 2026-12-26T20:21:31Z at `f9382b438decb2e57994b32f80c6c39807ca6f7c` (PR head `5adb070e`; source branch `chore/docs-gitignore-index-pytest` absent from origin); PR `#467` merged 2026-12-26T20:11:12Z at `c2f2598d71c1dceb741df35ae94776622b9d3d19` (PR head `3bed7fbb`; source branch `fix/453-video-cached-platform-scope` absent from origin). Open PRs observed: `#423` Draft, `#424` Draft, `#455` Open, `#456` Draft (write-boundary audit hold, head `8d07d19b` unchanged), `#465` Draft (registration left to its own Draft PR, head `4b6fcfba`), `#468` Draft at `da037a9e` (acceptance hold on rights boundary and chapter-transition scope; not developed), `#469` Draft at `9d9c7ca9`. Live GitHub state was observed read-only for PR states/head refs and open counts only; no live check or test pass is claimed; repository checks are offline; real-account platform delivery, real audio/voice/avatar generation, real provider egress and named human review remain `NOT_RUN`.
> Last verified: 2026-12-27 (Wave 3 governance closeout baseline on protected `main` @ `0bbe073d`). Summarizes the seven merged Wave 3 PRs `#377`/`#441`/`#442`/`#443`/`#444`/`#445`/`#438`, the superseded close of `#421` after `#440` and `#443` landed (deferred clauses stay on Draft `#424`), and closed Issues `#256`/`#258`. Only offline repository verification was run; real-account platform delivery, real audio/voice/avatar generation, real provider egress and named human review remain `NOT_RUN`.
> Last verified: 2026-12-27 (PR #438 main sync onto protected `main` @ `118ab6a2`; Refs #294/#437/#438). Preserves #441 ASR egress/cost grants with UNKNOWN reconciliation, #442 compose project lock and crash recovery, #443 graphic visual-evidence re-cut, #444 Easel runtime safety and M5 preflight, #445 honest test reporting, #438 operator BGM library effective-window >=18 dB metering from offset zero, and the #377 native-tail mix with the #438 looped-main sidechain fix; offline tests only, no provider egress, real voice/avatar render, human listening or publication acceptance.
> Last verified: 2026-12-27 (Issue #258 AC1–AC4, `fix/258-ci-skill-baseline`, based on `main` @ `fa527ff5`). The repository baseline now resolves a worktree-local `.agents/skills` store before the host-wide `~/.agents/skills` store without writing to the global store, and `runtime/content-skill-status.json` records `verified_on: 2026-12-27` / `verified_branch: main`. Standalone skip-capable suites use `scripts/test_harness.py`, which reports PASS and SKIP separately, states executed counts, never prints `All N passed` when anything was skipped or zero executed, and fails a zero-declared suite. `scripts/dev_check.py` classifies reproducible repo checks apart from host-specific/environment-blocked ones and never counts a skip as a pass. Offline repository verification only; `#433` Git fail-closed behavior is unchanged; host-wide multi-repo skill sync is `NOT_RUN`.
> Last verified: 2026-12-27 (main sync for PR #443: `main` @ `d631ab4e` includes #441 ASR egress/cost authorization and #442 compose lock/recovery alongside the #424 graphic visual-evidence re-cut). Offline only; live platform delivery remains `NOT_RUN`.
> Last verified: 2026-12-27 (Issue #256 AC2–AC4 runtime safety, based on `main` @ `84d788a5`). Engine switch keeps active/role coherent, the host resolves the active engine tree and blocks lock mismatch or alias/overlap roots, resolution rejects alias/escape/overlap paths, the media-use trusted lock binds `verb_prefix` to the approved baseline, and M5 preflight fails closed before high-cost stages when required visual-QC/Easel runtimes are missing. Synthetic fixtures and mocked verification only; the pin stays v0.3.0 @ `bb3c8ff`.
> Last verified: 2026-12-26 (re-cut of #424 on `main` @ `176973ae`; Refs #253 #255 #295; supersedes the remaining #421 graphic clauses). Current graphic briefs that declare `visual_evidence_required` enforce the declared per-image role/origin/ALT/AIGC/rights/placement contract, bind image and rights-document bytes into copy approval and receipts (`visual_binding`), and require a bound receipt before handoff (an unbound local receipt is `RECONCILE_DELIVERY`, never promoted). The Studio preview check normalises Windows newlines; live platform delivery remains `NOT_RUN`.
> Last verified: 2026-12-27 (fix/319-compose-lock-and-recovery, based on protected `main` @ `d631ab4e`; Issue #319 extraction from PR #423). Adds a project-level video transaction lock and crash recovery around compose, M5 and packaging writes; interrupted attempts restore the previous canonical video SHA-256 and receipts; failed declared avatar/post-processing blocks review promotion; successful replacement invalidates old byte-bound QC and human review. Offline tests only; no real voice, avatar or live platform acceptance.

> Last verified: 2026-12-27 (PR #438 `feat/437-bgm-library`, synced with `main` @ `118ab6a2`; Refs #294/#437/#438). The fixed v0.3 adapter mixes declared narration, music and effects over the rendered native bed without padding the audible native bus (decoded native coverage is verified exactly before ducking, and the ducking pass loops the main input bounded to the picture samples so ffmpeg 8.0.1 sidechaincompress cannot drop tail frames at main EOF, tolerating at most one grain frame of rounding with no silence padding); a short native bed or failed mix leaves the reviewed final untouched, and the operator BGM library's measured effective-window `bgm_volume` (at least 18 dB below narration, from voice offset zero) drives that local mix unchanged. Local candidate only; no engine upgrade, publication or listening acceptance.

> Last verified: 2026-12-27 (Draft PR #377 re-cut on `main` @ `e381b5d0`; Refs #294). The fixed v0.3 adapter mixes declared narration, music and effects over the rendered native bed without padding the audible native bus; a short native bed or failed mix leaves the reviewed final untouched. Local candidate only; no engine upgrade, publication or listening acceptance.
> Last verified: 2026-12-26 (Draft #370 `fix/visual-material-advice` candidate, based on `main` @ `2f5d5987`). Adds opt-in read-only local storyboard material advice to `make_content.py check --visual-advice`; no render, rights grant or file write, and the Draft is not merged.
> Last verified: 2026-12-26 (Draft PR #376, Refs #294, based on `main` @ `2f5d5987`). Declared looping BGM is checked for picture/audio span coverage before the adapter copies or burns subtitles; zero `bgm_volume`, the previous final and all review/publication gates are preserved. Local candidate only; no engine upgrade, publication or listening acceptance.
> Last verified: 2026-12-26 (fix/306-qc-artifact-binding-governed, based on protected `main` @ `2f5d5987`; Issue #306). Technical QC receipts bind the measured video SHA-256; unchanged bytes stay current, same-path replacement or legacy path-only receipts are stale, mutable input or a failed QC process cannot promote an old PASS, and fresh QC on current bytes restores validity. Human review and publication gates remain closed; assembler atomicity is separate (#319).
> Last verified: 2026-12-26 (#364 authored SRT overlap guard, merged with `main` @ `01d89150`). Direct assembly rejects overlapping or out-of-order authored SRT cues, and cues whose duration collapses on the ASS centisecond grid, before resolving or invoking the renderer; touching cues remain valid and #431 atomic compose promotion is unchanged. This is a local candidate result, not a production or live acceptance claim.
> Last verified: 2026-12-26 (`fix/video-current-evidence-source-bytes`, PR #365, based on `main` @ `ce963883`). The VIDEO preflight `evidence_links` gate adds `_video_source_bytes`: it rechecks the current bytes of locally authorized ClaimLedger sources against the evidence pack digest and reports `EVIDENCE_SOURCE_STALE`, `EVIDENCE_SOURCE_INVALID` or `EVIDENCE_SOURCE_MISSING` before production, without rewriting the copy-review record. This is an offline file-equality check, not proof of factual relevance, review or publication.
> Last verified: 2026-12-26 (`fix/300-reviewed-video-selection`, PR #334, Refs #300; merged onto `main` @ `01d89150`). `video_deliver.py` packs and hands off only the final target named by the STRICT production receipt whose CURRENT PASS QC binds the measured video SHA-256; missing, replaced or stale selections are refused, the blurred horizontal carrier stays diagnostic-only, and handoff requires a named human-review decision bound to that exact `video_target` and `video_sha256`. No publication authority.
> Last verified: 2026-12-26 (`feat/graphic-account-isolation-image-strategy`, based on `main` @ `bf1a62f2`). Adds per-account browser profile isolation and logged-in identity checks for graphic delivery, skill-driven `codex -> minimax -> html` image routing with a vendored reference corpus and `knowledge-comic` card, preview/attempt receipt separation (`write_delivery_receipt`), and route-based `platform_delivery.py status` / self-test checks. Live platform acceptance remains `NOT_RUN`.
> Last verified: 2026-12-26 (PR #368 `fix/remotion-preflight-browser-readiness`). Remotion preflight accepts a selected local browser only when it reports a recognizable browser version within the probe timeout; this checks local browser readiness only, not a render or authorization.
> Last verified: 2026-12-26 (#320 offline ASR boundary, based on `main` @ `2f5d5987`). Recovers the bounded #332 offline narration ASR boundary: no default online provider or MiniMax CLI call; missing evidence is `SKIPPED` with manual listening required, and account-bound automated review stops before render. No live provider, credential, spend or publication.
> Last verified: 2026-12-26 (#320 explicit online ASR egress/cost authorization, based on `main` @ `176973ae`). Adds an offline-verifiable opt-in contract: a grant bound to `(audio_sha256, processor, purpose, expires_at, cost_scope)` is required before any online call; invalid/expired/naive/mismatched/exceeded grants fail closed with zero credential reads and zero transport calls; audio bytes are read once and the verified bytes are uploaded; persisted `receipts/asr-usage.json` usage blocks grant replay (keeping `DELIVERED` reconciliation counted and releasing `NOT_DELIVERED`); any `UNKNOWN` transport outcome (including non-OSError adapter exceptions) records a reconciliation-required receipt and blocks blind retry or acceptance until a named human reconciles it. Default offline/manual behavior and `production_ready: false` / `publish_authorized: false` remain unchanged; real provider egress, credentials, billing and human listening are `NOT_RUN`.
> Last verified: 2026-12-26 (#294 Draft #375, based on `main` @ `224c2066`). Formal and asset video QC reject missing decoded picture coverage across the media timeline and write formal QC JSON as UTF-8 on legacy consoles; this is a local candidate, not a production- or platform-acceptance claim.
> Last verified: 2026-12-24 (`feat/x-articles-wechatsync-draft`, PR #420, based on `main` @ `63b46a20`). Adds X Articles draft-only sync (`wechatsync:x`), first-release distribution planning (`graphic_daily.py`), platform compliance/provenance ledger (`graphic-platforms.yaml`), offline channel health (`platform_delivery.py health`), and unified `image_router`, `browser_runtime`, `creator_grill` gate, `batch_deliver.py --manifest`, and `draft_attempts.py supersede`; isolates Juejin profile (`.runtime/juejin-browser`) and enforces WeChatSync extension `>= 2.0.11`. Live platform acceptance, Juejin login, and token rotation remain external operator steps.
> Last verified: 2026-12-22 against production code on `main` at `dc1620d5`. Live platform acceptance is recorded separately from repository verification.
> Last verified: 2026-12-26 (#374 Easel subtitle size override, based on `main` @ `224c2066`). `scripts/assemble_easel.py` accepts an optional `--sub-size` for SRT/shot-caption base size, keeps the default and authored ASS styles, and refuses invalid or conflicting values before rendering. Local tests only; no platform or human acceptance.

> Last verified: 2026-12-26 (#311 offline candidate). Protected `main` @ `bf1a62f2`; #311 is an isolated offline candidate, not a live engine result.
> Last verified: 2026-12-26 (PR #438, Refs #437, reconciled with `main` @ `176973ae`). Adds the operator BGM library (`config/media/bgm-library.json` with The king / Winning game / Among the stars / Lifetime / Coming days): audio and `contentops.media-rights-review/v1` records stay under `assert/bgm/` or `CONTENTOPS_BGM_LIBRARY`, `make_content.py answer --bgm library [--bgm-track <id>]` records and re-answers the policy (manual/off disables the block; interactive default stays `none`), and M5 copies one cleared track whose rights record binds `audio_sha256`, measures the actual narration and the imported track over the assembled narration program window with `measure_audio` (the track is looped when shorter and truncated at the window end, like the pinned Easel BGM placement), derives the linear `bgm_volume` from `bgm_planner` gain math for the `>=18 dB` target, and passes `bgm` / measured `bgm_volume` to the storyboard. Missing files, unbound rights, silence, invalid measurements or an unknowable program window fail closed; local audio/rights sidecars stay ignored for every supported suffix; no download, network, provider call or publication approval, and final-mix/auditory verification or any path beyond the narration window (native dialogue, post-processed H3 bookends) is not claimed. On the fixed v0.3 native-audio-tail path, this measured linear `bgm_volume` is applied unchanged by the local mix while the audible native bus stays unpadded and a short native bed still fails closed.
> Last verified: 2026-12-20, `main` @ `1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e` (documentation-only #356, [CI 50511190476](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50511190476) passed all three checks). The #292 candidate adds offline visual advice only, not merged or platform-tested.
> Last verified: 2026-12-19 — `main` @ `f633d16bc5d03b873ec28db7f047eeffa1033ac9`; Video composition now stages beside the destination, validates full decoding, then atomically replaces it. QC from an older or changed file is no longer valid for the workbench or strict producer. No editor/native acceptance was run.

## What runs

| Area | Verified repository capability | Operational reference |
| --- | --- | --- |
| Research and shared production | Account routing, signed pre-copy research, linked claims and evidence, reviewed copy, and Bundle handoff. `make_content.py` is the stable production entry. | [Lifecycle](CONTENT-LIFECYCLE-STAGES.md) · [Research](PRECOPY-RESEARCH.md) · [Runbook](RUNBOOK.md) |
| Graphic and text | Seven platforms and two accounts can be planned as 14 targets. The shared delivery brief, native packaging, applicable draft checks and account lock are implemented. Offline validation has passed. | [Platform delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) · [Platform status](PLATFORM-INTEGRATION-STATUS.md) |
| X editorial | Manual posting for short posts (`MANUAL_ONLY`) plus draft-only `wechatsync:x` sync for X Articles (never publishes), with account-scoped packaging, draft suggestions and local metrics review. Confirmed handles and alias rules are maintained in the delivery spec. | [X entry and identity](SPEC-PLATFORM-DELIVERY-AUTOMATION.md#24-x-身份隔离) · [X local learning](X-LOCAL-LEARNING-LOOP.md) |
| Video | The pinned Easel path, video production and QC, native delivery packs and human review are available. Dual-account real delivery has acceptance work pending. | [Quality standard](QUALITY-STANDARD.md) · [Real video acceptance](REAL-DELIVERY-ACCEPTANCE.md) |
| Operations | The daily brief reads editorial and platform planning, the graphic target matrix and account style samples. Local metrics intake, experiment review and reader feedback intake are available. | [Editorial operations](EDITORIAL-OPS.md) · [Metrics review](METRICS-REVIEW.md) |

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

### Git — 2026-12-29 (remote branch archive and deletion pass)

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot).

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `15d951eb` (full `15d951eb8292da5e4f6c1f7bed0e5435db4cebd0`, protected; base before this closeout PR) |
| Remote branch cleanup | 25 non-main `closed`/`archived` remote branches archived to annotated tags `archive/branch-<slug>-<sha8>` on `origin` (25/25 commit SHAs verified) and deleted from `origin` (`25 deleted, 0 failed`); tag-to-commit mapping recorded in each entry's `note` in `config/governance/branch-registry.json` |
| Live non-main remote branches | At base: 1 (`feat/video-reviewed-platform-chain` for open Draft `#423`, kept open per Owner decision); plus this closeout PR's branch (`chore/remote-branch-archive-closeout-20261229`, auto-registered) |
| Open PRs | 1 Draft PR (`#423`) at base plus this closeout PR (`#518`) |
| Open Issues | 19 (19 `ready-for-human`) |
| Remote branches | 2 at base (`main` + `#423` branch), 3 with this closeout branch open; all registered (0 unregistered) |
| Registry entries | 179 before self-entry (`chore/gov-branch-closeout-20261229` for merged PR #517 set from stale `active` to `merged` at `15d951eb`), 180 including self-entry (1 persistent, 2 active, 131 merged, 16 archived, 30 closed) |
| Not run | Offline checks only; real-account platform delivery, real render, provider egress and named human acceptance remain `NOT_RUN` |

### Git — 2026-12-29 (PR #511–#516 registry closeout)

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot).

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `115092f4` (full `115092f4d2439ace111f162587896d098f8408cd`, protected; base before this closeout PR) |
| Merged PRs | `#511` (`feat/423-b1-asr-local`, `a7b4f0db`, merged 2026-12-29T03:16:01Z; already `merged`), `#512` (`feat/423-b2-recording-derivative`, `ade286c2`, merged 2026-12-29T03:52:04Z), `#513` (`fix/311-m5-motion-omitted-tests`, `0f6167d9`, merged 2026-12-29T03:57:15Z), `#514` (`feat/423-b4-hyperframes-import`, `df2b2fac`, merged 2026-12-29T04:26:03Z), `#515` (`fix/wire-remaining-omitted-tests`, `e8efae1d`, merged 2026-12-29T04:58:10Z), `#516` (`feat/423-b3-stock-selection`, `115092f4`, merged 2026-12-29T05:13:52Z; `#512`–`#516` set from stale `active` to `merged`) |
| Open PRs | 1 Draft PR (`#423`) at base plus this closeout PR (`#518`) (`#517`) |
| Open Issues | 19 (all `ready-for-human`) |
| Remote branches | 26 non-main remote branches on `origin` plus this PR's branch (27 remote branches with this PR open, all registered); 2 `active` registry entries (`#423`, `#517`) |
| Archived entries note | `docs/199-project-state-closeout` and `feat/208-shared-graphic-workflow` lack a branch-name ref on `origin`; archived commits `43b71119` and `3b2fec9a` remain reachable on `origin/refactor/p0-dna-multi-engine` and local branches. Closed PR refs (`#424`, `#481`–`#490`, `#502`) deliberately preserved on `origin` |
| Registry entries | 179 including self-entry (1 persistent, 2 active, 130 merged, 16 archived, 30 closed) |
| Not run | Offline checks only; real-account platform delivery, real render, provider egress and named human acceptance remain `NOT_RUN` |

### Git — 2026-12-29 (PR #507–#509 closeout)

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot).

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `4ce78736` (full `4ce7873674b18e232bbe495fb86abcf1155524c8`, protected) |
| Merged PRs | `#507` (`chore/gov-closeout-506`, `e2eba40b`, merged 2026-12-28T18:56:50Z; marked `#506` merged and retired `#383`), `#508` (`fix/254-ac4-design-router-fail-closed`, `27ba33b6`, merged 2026-12-28T19:37:04Z; Issue `#254` AC4 fail-closed approval via `handoff.check`, Issue `#254` closed), `#509` (`docs/255-boundary-closeout`, `4ce78736`, merged 2026-12-28T19:50:15Z; Issue `#255` boundary decisions: AC3 v1 union, AC5 append-only archive, `.pdf` discover-then-refuse sentinel, Issue `#255` closed) |
| Open PRs | 1 Draft PR (`#423`) |
| Open Issues | 19 (all `ready-for-human`) |
| Remote branches | 0 unregistered remote branches on `origin` |
| Registry entries | 171 (1 persistent, 1 active, 123 merged, 16 archived, 30 closed) |
| Not run | Offline checks only; real-account platform delivery, real render, provider egress and named human acceptance remain `NOT_RUN` |

### Git — 2026-12-29 (PR #506 & #383 registry closeout)

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot).

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `a00db0cc` (full `a00db0ccc0be98a89729bbe0522dc38ccda30a07`, protected) |
| Merged PRs | `#506` (`chore/gov-closeout-500-505`, merged 2026-12-28T18:15:31Z at `a00db0cc`; remote branch absent from `origin`) |
| Retired registry entry | `#383` (`docs/contentops-rollout-governance`, `d5aff126`, merged 2026-12-21T07:39:36Z) removed from `config/governance/branch-registry.json` per AGENTS.md §10; 0 retire-due at `2027-01-05` |
| Open PRs | 1 Draft PR (`#423`) |
| Open Issues | 21 |
| Remote branches | 0 unregistered remote branches on `origin` |
| Registry entries | 168 (1 persistent, 1 active, 120 merged, 16 archived, 30 closed) |
| Not run | Offline checks only; real-world platform delivery, real render, provider egress and named human acceptance remain `NOT_RUN` |

### Git — 2026-12-29 (PR #500–#505 closeout reconciliation)

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot).

| Item | Live verified value |
| --- | --- |
| Default branch | `main` @ `5b6624f0` (full `5b6624f0a87a70c2c0ee5c7c49dda1e0f13ea9dc`, protected) |
| Merged PRs | `#504` (`bcb25b55`, `docs/sync-2026-12-29`, merged 2026-12-28T16:47:53Z), `#500` (`618ba6d3`, `test/254-ac2-isolate-tamper-cases`, merged 2026-12-28T17:12:27Z), `#501` (`ee2423da`, `fix/462-manim-timing-fidelity`, merged 2026-12-28T17:28:11Z), `#503` (`76bc3d6b`, `refactor/254-ac3-single-transition-helper`, merged 2026-12-28T17:41:09Z), `#505` (`5b6624f0`, `feat/255-ac2-hint-wiring`, merged 2026-12-28T17:56:41Z) |
| Closed superseded | `#502` (`chore/gov-closeout-481-490-496-499`) closed 2026-12-28T17:02:31Z as superseded by PR `#504` (`bcb25b55`); remote ref preserved on `origin` |
| Open PRs | 1 Draft PR (`#423`, `feat/video-reviewed-platform-chain`) |
| Open Issues | 21 (`#254` and `#255` remain open for Owner decisions; 19 `ready-for-human`) |
| Remote branches | 0 unregistered remote branches on `origin` |
| Registry entries | 168 (1 persistent, 1 active, 120 merged, 16 archived, 30 closed) |
| Not run | Offline checks only; real-account platform delivery, real voice/avatar/Manim renders, provider egress and named human review remain `NOT_RUN` |

### Git — 2026-12-29 (PR #496–#499 closeout reconciliation)

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot).

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `f5915c00` (full `f5915c00c7394d24f3a809b5e729babb23d5b944`, protected) |
| Merged PRs | `#499` (`c6af4ddd`, registry reconciliation), `#497` (`92adc7d0`, Issue `#255` AC1/AC2/AC5 evidence regressions), `#496` (`ba9c613d`, Issue `#462` closed; 5 extra Manim scenes, `sub_beats`, TinyTeX probe; real render `NOT_RUN`), `#498` (`f5915c00`, Issue `#254` AC2 single motion-backend authority) |
| Registry entries | 163 (1 persistent, 2 active, 115 merged, 16 archived, 29 closed) after marking the four merged branches and adding the `docs/sync-2026-12-29` self-entry |
| Not run | Offline checks only; real-account platform delivery, real voice/avatar/Manim renders, provider egress and named human review remain `NOT_RUN` |

### Git — 2026-12-28 (PR #492 live reconciliation)

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot).

| Item | Live verified value |
| --- | --- |
| Default branch | `main` @ `c124264b` (protected) |
| Open PRs | 2 (`#423` Draft preserved, `#492` Open self) |
| Open Issues | 22 (3 `ready-for-agent`: `#254`/`#255`/`#462`; 19 `ready-for-human`, incl. reopened `#464`) |
| Remote branches | 27 on `origin` (0 unregistered) |
| Registry entries | 158 (1 persistent, 2 active, 110 merged, 16 archived, 29 closed) |

### Git — 2026-12-28 (Issue #461 / #140-T5 M5 pipeline extraction)

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot).

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `a0a9cc6f` (offline verification only) |

### Git — 2026-12-27 (PR #455 governance snapshot)

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot).

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `f9382b43` (full `f9382b438decb2e57994b32f80c6c39807ca6f7c`; observed via `git ls-remote origin refs/heads/main` at 2026-12-27T04:23:29+08:00 / 2026-12-26T20:23:29Z; prior #454 snapshot recorded `e381b101`) |
| Merged PRs | `#466` merged 2026-12-26T20:21:31Z at `f9382b438decb2e57994b32f80c6c39807ca6f7c` (PR head `5adb070e`; source branch `chore/docs-gitignore-index-pytest` absent from origin); `#467` merged 2026-12-26T20:11:12Z at `c2f2598d71c1dceb741df35ae94776622b9d3d19` (PR head `3bed7fbb`; source branch `fix/453-video-cached-platform-scope` absent from origin) |
| Open PRs (7) | `#423` Draft, `#424` Draft, `#455` Open, `#456` Draft (write-boundary audit hold, head `8d07d19b` unchanged), `#465` Draft (registration left to its own Draft PR, head `4b6fcfba`), `#468` Draft at `da037a9e` (acceptance hold: rights boundary and chapter-transition scope; not developed here), `#469` Draft at `9d9c7ca9` |
| Open Issues | 29 open Issues observed at the same snapshot |
| Not run | GitHub was observed read-only for PR states/head refs and open counts only; no live check or test pass is claimed; repository checks are offline; real-account platform delivery, real audio/voice/avatar render, real provider egress and named human review remain `NOT_RUN` |

### Git — 2026-12-27 (Wave 3 governance closeout)

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `0bbe073d` (prior #445 sync recorded `fa527ff5`; #438 sync recorded `118ab6a2`) |
| Wave 3 merged PRs | `#377`, `#441`, `#442`, `#443`, `#444`, `#445`, `#438` |
| Closed superseded | PR `#421` closed on 2026-12-27 after `#440` (`3e61ab64`) and `#443` (`d3f7fb43`) landed; deferred clauses stay on Draft `#424`; remote branch `b5a0e444` retained |
| Closed issues | `#256`, `#258` |
| Not run | Real-account platform delivery, real audio/voice/avatar render, real provider egress and named human review remain `NOT_RUN` |

### Git — 2026-12-27 (#438 synced with #441–#445)

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `118ab6a2` (prior PR #445 sync recorded `fa527ff5`) |

### Git — 2026-12-26 (#377 re-cut candidate)

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `d631ab4e` |

### Earlier snapshot — 2026-12-26 (#370 baseline)

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `2f5d5987` |

### Forced motion rerender — 2026-12-26 (#311 offline candidate)

| Property | Verified value |
| --- | --- |
| Default branch | `main` @ `bf1a62f2` (read-only remote check) |
| Candidate | Targeted forced motion rerender, offline FFmpeg and adapter tests; engine runtime not run. |

### Git — 2026-12-24

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `63b46a20` |

### Git — 2026-12-22

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `dc1620d5` |

### Git — 2026-12-20 verified default branch

| Item | Verified result |
|---|---|
| Default branch | `1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e`; documentation-only #356 merged; [CI 50511190476](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50511190476) passed its three checks. |
### Git — 2026-12-19 video-candidate base (read-only remote verification)

| Item | Observed |
|---|---|
| Default branch | `main` @ `f633d16bc5d03b873ec28db7f047eeffa1033ac9` |
