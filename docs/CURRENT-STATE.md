# Current State

[English](CURRENT-STATE.md) | [简体中文](CURRENT-STATE.zh-CN.md)

> Last verified: 2026-12-26 (#424, `6733a6b5`). Graphic local draft writing preserves original line endings and Studio preview comparison normalizes CRLF/CR for Windows acceptance; an unbound local receipt now stays `RECONCILE_DELIVERY` with no handoff source instead of `AWAITING_MANUAL_PUBLICATION`. No live platform status is upgraded.
> Last verified: 2026-12-25 Graphic visual candidate based on `main` @ `bf1a62f2`; #420 is merged, #421/#422 remain independent drafts. New current graphic approvals bind actual images, rights and local rendition; X non-API draft, image upload and readback fail closed, manual native editor only. No live platform status is upgraded.
> Last verified: 2026-12-24 (`feat/x-articles-wechatsync-draft`, PR #420, based on `main` @ `63b46a20`). Adds X Articles draft-only sync (`wechatsync:x`), first-release distribution planning (`graphic_daily.py`), platform compliance/provenance ledger (`graphic-platforms.yaml`), offline channel health (`platform_delivery.py health`), and unified `image_router`, `browser_runtime`, `creator_grill` gate, `batch_deliver.py --manifest`, and `draft_attempts.py supersede`; isolates Juejin profile (`.runtime/juejin-browser`) and enforces WeChatSync extension `>= 2.0.11`. Live platform acceptance, Juejin login, and token rotation remain external operator steps.
> Last verified: 2026-12-22 against production code on `main` at `dc1620d5`. Live platform acceptance is recorded separately from repository verification.

## What runs

| Area | Verified repository capability | Operational reference |
| --- | --- | --- |
| Research and shared production | Account routing, signed pre-copy research, linked claims and evidence, reviewed copy, and Bundle handoff. `make_content.py` is the stable production entry. | [Lifecycle](CONTENT-LIFECYCLE-STAGES.md) · [Research](PRECOPY-RESEARCH.md) · [Runbook](RUNBOOK.md) |
| Graphic and text | Seven platforms and two accounts can be planned as 14 targets. The shared delivery brief, native packaging, applicable draft checks and account lock are implemented. Offline validation has passed. | [Platform delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) · [Platform status](PLATFORM-INTEGRATION-STATUS.md) |
| X editorial | Manual local packages for short posts, Threads, Longer Posts and Articles (`MANUAL_ONLY`); historical `wechatsync:x` external use is policy-blocked, with account-scoped packaging, draft suggestions and local metrics review. Confirmed handles and alias rules are maintained in the delivery spec. | [X entry and identity](SPEC-PLATFORM-DELIVERY-AUTOMATION.md#24-x-身份隔离) · [X local learning](X-LOCAL-LEARNING-LOOP.md) |
| Video | The pinned Easel path, video production and QC, native delivery packs and human review are available. Dual-account real delivery has acceptance work pending. | [Quality standard](QUALITY-STANDARD.md) · [Real video acceptance](REAL-DELIVERY-ACCEPTANCE.md) |
| Operations | The daily brief reads editorial and platform planning, the graphic target matrix and account style samples. Local metrics intake, experiment review and reader feedback intake are available. | [Editorial operations](EDITORIAL-OPS.md) · [Metrics review](METRICS-REVIEW.md) |

The current Easel pin is `v0.3.0` at `bb3c8ff0463f`. TrendRadar is pinned to `v6.11.0` at `ceabb027`. Availability on a given host depends on its installed runtime and permitted configuration. [Easel lock](../runtime/easel.lock.json) · [TrendRadar lock](../runtime/trendradar.lock.json)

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

### Git — 2026-12-25

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `bf1a62f2` |

### Git — 2026-12-24

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `63b46a20` |

### Git — 2026-12-22

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `dc1620d5` |
