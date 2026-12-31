# Current State

[English](CURRENT-STATE.md) | [简体中文](CURRENT-STATE.zh-CN.md)
> Last verified: 2027-01-01 against the #550 branch base `main` @ `aac25b0c` (branch `feat/550-round2-material`, Draft PR #559). The M5 motion engine is an explicit, registered choice: account DNA no longer selects or blocks an engine (`motion_profile.backend` removed from both video account files). `engine_registry.py`, `shot_engine.py` and `scripts/engine_render.py` give one `probe -> render -> compose` contract and `contentops.engine-receipt/v1` receipts. Round 2 added the evidence-binding shot spec (`stage` objects, `media` windows, `typography`, `data.measurement`) and full candidates through pillow-ffmpeg, HyperFrames 0.10.75 and Remotion 4.0.551 (`remotion-film`). Round 3 fixes the Audit 2 blockers: frozen frames decode by exact source frame number and the on-screen labels/rows are derived from the verified measurement record; the same project and spec switch safely across engines (pillow-ffmpeg -> hyperframes -> remotion-film to storyboard, with rollback and stale-manifest cleanup); HyperFrames playback-window borders are their own timed clip; the probe and preflight require GSAP and the font. Both final internal films re-timed to 51.567 s (future-intelligence) and 46.067 s (1024) pass every hard `video_eval` check (static hold 1.0 s / 1.2-1.4 s); the video main chain is HyperFrames 0.10.75 shot-spec rendering plus FFmpeg compose, with Pillow 12.3.0 + FFmpeg as the independent cross-check and explicit offline fallback; Remotion 4.0.551 (`remotion-film` + clip templates), Manim 0.22.1, Motion Canvas 3.17.2, Huashu Art Motion, Huashu Motion and Easel v0.3.0 remain registered specialty / paused-pending-retest engines, and the engine registry and shot engine stay engine-neutral (no default engine is hard-bound; DNA never selects a backend). The founder benchmark, pinned Easel runtime, real 1024 screen recording, subjective/named review, same-engine template ablation and continuous-vs-splice comparison remain `NOT_RUN`. Round 10 cleanup retired the v0.2.1 rollback engine and its `.runtime/easel/` tree (`runtime/easel-pins.json` declares only v0.3.0; provenance is per engine at `runtime/easel-runtime-<engine_id>.json`), removed the legacy `visual.motion.allowed` / `forbidden` effect whitelist from both video account DNA files and the Easel profile generator/validators, and deleted the per-caption-line single-shot card collage scripts (`build_motion_film.py`, `split_narration_lines.py`, `build_code_animation_sample.py`, `package_code_animation_sample.py`, `presenter_opening.py`) with their tests; whole-screen replace transitions and the old fixed tail-silence pacing are recorded as retired. [Round 1 report](../research/animation/2026-12-31-round1-decoupling-engine-report.md) · [Round 2 report](../research/animation/2026-12-31-round2-decoupling-report.md) · [Round 3 final report](../research/animation/2026-12-31-round3-final.md) (2027-01-01 re-check: later commits f57c54cf and de163f00 only removed residual retired Easel v0.2.1 paths, synced their tests, and recorded the Piper lock measurement; no facts on this page changed.)

## What runs

| Area | Verified repository capability | Operational reference |
| --- | --- | --- |
| Research and shared production | Account routing, signed pre-copy research, linked claims and evidence, reviewed copy, and Bundle handoff. `make_content.py` is the stable production entry. | [Lifecycle](CONTENT-LIFECYCLE-STAGES.md) · [Research](PRECOPY-RESEARCH.md) · [Runbook](RUNBOOK.md) |
| Graphic and text | Seven platforms and two accounts can be planned as 14 targets. The shared delivery brief, native packaging, applicable draft checks and account lock are implemented. Offline validation has passed. | [Platform delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) · [Platform status](PLATFORM-INTEGRATION-STATUS.md) |
| X editorial | Manual posting for short posts (`MANUAL_ONLY`) plus draft-only `wechatsync:x` sync for X Articles (never publishes), with account-scoped packaging, draft suggestions and local metrics review. Confirmed handles and alias rules are maintained in the delivery spec. | [X entry and identity](SPEC-PLATFORM-DELIVERY-AUTOMATION.md#24-x-身份隔离) · [X local learning](X-LOCAL-LEARNING-LOOP.md) |
| Video | The engine-neutral shot-spec main chain is HyperFrames 0.10.75 shot-spec rendering (`scripts/engine_render.py --engine hyperframes`) plus FFmpeg compose (`scripts/engine_render.py --compose`); Pillow 12.3.0 + FFmpeg is the independent cross-check and explicit offline fallback. Remotion 4.0.551, Manim 0.22.1, Motion Canvas 3.17.2, Huashu Art Motion, Huashu Motion and Easel v0.3.0 stay registered specialty / paused-pending-retest engines. Video production and QC, native delivery packs and human review are available. Dual-account real delivery has acceptance work pending. | [Quality standard](QUALITY-STANDARD.md) · [Real video acceptance](REAL-DELIVERY-ACCEPTANCE.md) |
| Operations | The daily brief reads editorial and platform planning, the graphic target matrix and account style samples. Local metrics intake, experiment review and reader feedback intake are available. | [Editorial operations](EDITORIAL-OPS.md) · [Metrics review](METRICS-REVIEW.md) |

The current Easel pin is `v0.3.0` at `bb3c8ff0463f`. TrendRadar is pinned to `v6.11.0` at `ceabb027`. Availability on a given host depends on its installed runtime and permitted configuration. [Easel lock](../runtime/easel.lock.json) · [TrendRadar lock](../runtime/trendradar.lock.json)

`resolve_easel.py --bootstrap` targets the active engine's declared pin root (`.runtime/easel-v030`) and fails closed before mutation when that root overlaps another declared engine root or traverses a symlink/junction alias. `bootstrap.ps1` and `bootstrap.sh` perform their existing toolchain and lock-file checks and then delegate to the same guarded resolver, propagating its exit code. This is repository code behavior verified with synthetic fixtures, static checks and parse-only native syntax checks only; no live runtime re-bootstrap was performed.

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

### Git — 2027-01-01 (#550 Round 10-15 re-check: main chain, workbench, safe-zone re-render)

Historical Issue #258 verification baseline: `main` @ `fa527ff5`.

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `aac25b0c`, the #550 branch base |
| Branch | `feat/550-round2-material`, Draft PR #559 |
| Scope | Re-checked this page against commits `f57c54cf` (residual retired Easel v0.2.1 path cleanup and test sync) and `de163f00` (Piper lock measurement); no facts above changed. Round 10 removed the v0.2.1 rollback engine, the effect whitelist and the per-caption-line collage chain; Round 11-13 delivered T1-T9 (main chain `make_content ... run --mode STRICT` to QC_PASSED, unified ledger and receipts, Project Host + CLI + loopback web workbench, rights ledger, compliance gate, 48h feedback); Round 14 produced a MiniMax subscription narration end to end (`projects/e2e-fi-fifo-minimax-r14`, 88.833 s); Round 15 re-rendered both accounts' films inside the safe-zone parameter model (`round15/safezone/`), measured faster-whisper `small`, and kept open-source TTS Chinese synthesis `NOT_RUN` |
| Not run | Named human review and audible blind review, 1024 real screen recording, 48h real platform data, device safe-zone check, compliance signatures, production voice clone, media-use trusted runtime, open-source TTS Chinese synthesis, safe-zone motion trade-off |

### Git — 2026-12-31 (#550 Round 3: final films, evidence-frame fix, engine decision)

Historical Issue #258 verification baseline: `main` @ `fa527ff5`.

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `aac25b0c`, the #550 branch base |
| Branch | `feat/550-round2-material`, Draft PR #559 |
| Scope | Exact source-frame evidence binding (`source_frame`/`source_start_frame`, `select=eq(n,frame)` decode, display rows/badges derived from the measurement record); safe same-project engine switch (generated clip replacement, rollback, stale manifest cleanup, adapter dispatch, GSAP/font probe in preflight); aligned frame boundaries, font weights and play-window borders; both accounts re-timed and rendered by pillow-ffmpeg, HyperFrames 0.10.75 and Remotion 4.0.551 (51.567 s / 46.067 s); `video_eval` all hard checks PASS (static hold 1.0 s / 1.2-1.4 s, advisory loudness PARTIAL); engine decision table and retired template list in the Round 3 report |
| Not run | Founder benchmark identity, real 1024 screen recording, subjective/named review, same-engine template ablation, continuous-vs-splice comparison, Easel/Manim/Motion Canvas/Huashu renders, production ADR-023 compositor switch, platform device safe area |

### Git — 2026-12-31 (#550 Round 2: normal entry, full candidates, three engines)

Historical Issue #258 verification baseline: `main` @ `fa527ff5`.

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `aac25b0c`, the #550 branch base |
| Branch | `feat/550-round2-material`, Draft PR #559 |
| Scope | Evidence-bound shot spec with state objects and media windows; M5 motion stage renders and registers shot-spec engines (pillow-ffmpeg, HyperFrames 0.10.75, Remotion 4.0.551 via `remotion-film`); full candidates for both accounts (47.933 s and 50.700 s) with pure and composed SHA; `video_eval` FAIL on static hold; 360px notes |
| Not run | Easel runtime, Manim/Motion Canvas/Huashu renders, real 1024 screen recording, subjective audio review, Windows CI re-run, named review |

### Git — 2026-12-31 (#550 Round 1 decoupling)

Historical Issue #258 verification baseline: `main` @ `fa527ff5`.

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `aac25b0c`, the #550 branch base |
| Branch | `feat/550-round2-material` @ `b197c694` (code) and `13808a48` (docs), Draft PR #559 |
| Scope | Offline engine-registry decoupling, probes and 8 s head-to-head samples; no production candidate or named review |
| Not run | Frozen Easel runtime, Remotion/Manim/Motion Canvas/Huashu renders, full episodes, publication |

### Git — 2026-12-30 (#550 baseline)

Historical Issue #258 verification baseline: `main` @ `fa527ff5`.

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `aac25b0c`, the fetched base for #550 |
| Scope | Offline T1 configuration, prompt and projection review |

### Git — 2026-12-29 (governance ledger closeout)

Historical Issue #258 verification baseline: `main` @ `fa527ff5` (retained for reference only, not the current snapshot).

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
