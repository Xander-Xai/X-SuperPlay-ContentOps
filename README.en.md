---
translation_of: README.md
language: en
translation_status: synced
---

# X-SuperPlay-ContentOps

> A multi-platform workflow for independent creators, from topic selection to post-publication review.

[简体中文](README.md) · English

> Last verified: 2026-12-29 (PRs #496–#499 merged on `main` @ `f5915c00`: #498 makes `contentops.motion-backend/v1` the single M5 motion-backend authority bound into the preflight receipt and motion stage; #496 adds 5 Manim scenes, `sub_beats` and a capability-only TinyTeX probe with real render `NOT_RUN`; #497 adds #255 evidence regressions; #499 reconciles the branch registry; offline checks only, live runs remain `NOT_RUN`).
> Last verified: 2026-12-28 (PR #491 video convergence candidate: fail-closed malformed intent, unreadable preview receipt, dual-branch avatar opt-out conflict, and preview marker; offline checks only, live runs remain `NOT_RUN`).
> Last verified: 2026-12-28 (`salvage/424-x-draft-source-fail-closed`: orphan historical `x-article-sync.md` without receipt fails closed on execute; dry-run stays ephemeral; offline only).
> Last verified: 2026-12-28 (PR #478 / #140-T4: extracted `m5_finalize.py` and dropped unused alias; offline only, behavior unchanged).
> Last verified: 2026-12-27 — synced with protected `main` @ `118ab6a2`: #441 explicit online ASR egress/cost grant, #442 compose project lock/crash recovery and #438 operator BGM library with #377 native-tail mix coexist; offline verification only, no publication.
> Last verified: 2026-12-27 — Draft #370 (`fix/visual-material-advice`): video production preflight supports opt-in, read-only local storyboard material advice (`check --visual-advice`). Advice does not grant production or publication and writes no files.
> Last verified: 2026-12-27 (Issue #258, `fix/258-ci-skill-baseline`) — Issue #258 adds the shared offline test harness (SKIP counted apart from PASS, explicit executed counts, no `All N passed` under skips), `dev_check` repo/host_specific classification, and read-only worktree-local skill-store priority; host-wide sync is `NOT_RUN`.
> Last verified: 2026-12-27 (Issue #256 AC2–AC4 runtime safety, based on `main` @ `84d788a5`). `easel_engine.py switch` keeps active/role coherent and refuses alias/overlap roots; `easel_host` resolves the active engine tree and blocks lock mismatch or alias/overlap roots; the resolver rejects alias/escape/overlap paths; the media-use trusted lock binds `verb_prefix` to the approved baseline; M5 preflights required runtimes before compose. Synthetic fixtures only; no live render or publication.
> Last verified: 2026-12-27 (main sync for PR #443: `main` @ `d631ab4e` includes #441 ASR egress/cost authorization and #442 compose lock/recovery alongside the #424 graphic visual-evidence re-cut). Offline only; live platform delivery remains `NOT_RUN`.
> Last verified: 2026-12-26 (re-cut of #424 on `main` @ `176973ae`; Refs #253 #255 #295; supersedes the remaining #421 graphic clauses). Current graphic briefs that declare `visual_evidence_required` enforce the declared per-image role/origin/ALT/AIGC/rights/placement contract, bind image and rights-document bytes into copy approval and receipts (`visual_binding`), and require a bound receipt before handoff (an unbound local receipt is `RECONCILE_DELIVERY`, never promoted). The Studio preview check normalises Windows newlines; live platform delivery remains `NOT_RUN`.
> Last verified: 2026-12-26 (Draft PR #376, Refs #294). Declared looping BGM must cover the picture timeline (<= 0.12 s head/tail gap) before handoff; an explicit zero `bgm_volume` stays muted and a failed check leaves the reviewed final untouched.
> Last verified: 2026-12-26 (fix/306-qc-artifact-binding-governed, based on protected main @ 2f5d5987; Issue #306). Technical QC receipts bind the measured video SHA-256; unchanged bytes stay current, same-path replacement or legacy path-only receipts are stale, mutable input or a failed QC process cannot promote an old PASS, and fresh QC on current bytes restores validity. Human review and publication gates remain closed; assembler atomicity is separate (#319).
> Last verified: 2026-12-26 (#311 offline candidate). A supported forced rerender bypasses only its selected motion placement and checks the resulting clip before completion.
> Last verified: 2026-12-26 (`feat/graphic-account-isolation-image-strategy`, based on `main` @ `bf1a62f2`). Adds per-account isolated browser profiles and logged-in identity checks (`account_profiles.py`, `platform_account_identities.json`); routes every graphic `asset_kind` through `codex -> minimax -> html` with vendored skill references and the new `knowledge-comic` card; separates preview/attempt receipts from verified receipts; replaces the self-test `x_api_sdk_available` check with `canonical_graphic_routes_tracked`. Registry statuses, live-readback `NOT_RUN` and manual publication boundaries are unchanged.
> Last verified: 2026-12-26 (#320 offline ASR boundary, based on `main` @ `2f5d5987`). The default online narration backcheck entry is disabled: missing detector evidence is `SKIPPED` with manual listening required, and account-bound automated runs stop without evidence. No live transfer, credential, spend or publication.
> Last verified: 2026-12-24 (graphic-workflow remediation branch, based on `main` @ `63b46a20`). Adds `scripts/batch_deliver.py` (`--manifest`), `scripts/creator_grill.py`, `scripts/graphic_image.py`, and `scripts/draft_attempts.py supersede`; seven platforms keep their own `scripts/*_deliver.py` entries while legacy `graphic_deliver.py` and dispatch stay fail-closed. WeChatSync refuses extensions below `2.0.11`; Juejin defaults to `.runtime/juejin-browser`; registry and manual publication boundaries are unchanged.
> Last verified: 2026-12-22, `main` @ `b23c3870`. Canonical handoff is `scripts/*_deliver.py` plus `x_longform.py`. Legacy bulk delivery and dispatch are fail-closed (`DEPRECATED_ENTRY_POINT`). X stays `MANUAL_ONLY`. Registry remains 1 `INTEGRATED` / 8 `PLANNED`. Live draft readback is `NOT_RUN`.
>
> Last verified: 2026-12-21, baseline `07f10311`. The seven graphic platforms each have one canonical `scripts/*_deliver.py` entry. The registry remains 9 rows (1 `INTEGRATED`: `x`; 8 `PLANNED`) and the publication count is 0.
> Last verified: 2026-12-20 — Candidate #292: see the runbook for opt-in, read-only video storyboard material advice; a suggestion does not release production.
> Last verified: 2026-12-19 — Video candidates replace prior output only after a full decode; the workbench checks QC against measured video bytes. A same-name rerender needs fresh QC; nothing is published.

ContentOps turns topics, sources, and original material into reviewable articles and videos, prepares each platform handoff, and brings publication receipts and performance data into the next editorial cycle. The long-term goal is to automate the full lifecycle, validating each platform, account, and action in turn.

**The current publishing policy is manual.** X uses a manual handoff package, and WeChat Official Account has an authorization-gated draft workflow. Consult the [platform registry](config/registry/platforms.json) and [integration status](docs/PLATFORM-INTEGRATION-STATUS.md) for other channels. Draft readback, human publication, and performance review each require their own evidence.

## Workflow and dual-line architecture

Both production lines share one evidence layer, account DNA, and signed pre-copy research gate, diverge by medium during production, and fan out by platform spec at delivery. Every stage is gated and leaves a receipt.

```mermaid
flowchart TB
    EXT["Strategy & Business Facts (external repos)<br/>X-SuperPlay-Strategy / OPC-Blueprint<br/>Content Bundle (status=approved) + read-only mirror"]

    subgraph L0["Shared Evidence & Decision Base (Layer 0: once per topic)"]
        E1["evidence/: SourceArtifact · ClaimLedger quote checks"]
        E2["hotspots/ (15 sources) / topic → Account DNA → ContentIntent → Brief"]
        E3["PRECOPY_RESEARCH signed gate (preresearch.py)"]
        E4["Unified entry: make_content.py · production_gates.py"]
        E1 --> E2 --> E3 --> E4
    end

    subgraph LG["GRAPHIC_TEXT + X Line (7 platforms)"]
        G1["Shared: graphic_brief.py · platform_audit.py · delivery_gate · draft_attempts"]
        G2["API draft: wechat_article (gzh_deliver.py → wechatpy:draft)"]
        G3["Bridge: zhihu · csdn · toutiao · weibo (wechatsync)"]
        G4["Direct editor: juejin (juejin_deliver.py → playwright:juejin)"]
        G5["X manual track: x_deliver.py · x_longform.py · x_daily.py (MANUAL_ONLY)"]
        G1 --> G2 & G3 & G4 & G5
    end

    subgraph LV["VIDEO Line (6 platforms)"]
        V1["M5 11 stages: m5_production.py + workflow/m5_*_stage.py"]
        V2["Compose & QC: Easel v0.3.0 / Huashu · qc_video.py · ASR backcheck"]
        V3["6-platform adapt: douyin · shipinhao · xiaohongshu_video · bilibili · kuaishou* · youtube"]
        V1 --> V2 --> V3
    end

    subgraph L3["Human Closure & Review (never auto-publishes)"]
        O1["Human review → manual publish → human records real URL"]
        O2["Metrics: wechat_metrics / bilibili_metrics (operator-gated) · offline CSV"]
        O1 --> O2
    end

    EXT --> L0
    E4 -->|"copy-to-graphic/v1"| G1
    E4 -->|"copy-to-video/v1"| V1
    G2 & G3 & G4 & G5 & V3 --> O1
```

> Status truth: `config/registry/platforms.json` currently has **9 rows** (1 `INTEGRATED`: `x`; 8 `PLANNED`) and 0 published URLs. An uploader exit 0 records `UPLOADER_EXIT_0` only; overseas candidates `threads` / `instagram` / `facebook` remain `PRE_CANONICAL` in [channel-candidates.json](config/registry/channel-candidates.json) and are not read by runtime routing.

## Platform matrix (`main` baseline)

> **What does "Registry status" mean?** `config/registry/platforms.json` tracks **verified live-account evidence**, not whether code exists:
> - **`INTEGRATED` (`MANUAL_ONLY`)**: `x` has a bound public account row (`x-superplay-english`) and is designed as a manual package, so offline tests satisfy integration.
> - **`PLANNED` (`DRAFT_ONLY`)**: `wechat_article`, `zhihu`, `csdn`, etc. **already have complete delivery code and offline tests**, but remain `PLANNED` until a public account is bound and a real draft-readback receipt is committed.
> - **`Delivery-only (unregistered)`**: `juejin`, `toutiao`, `weibo`, and `kuaishou` **also have complete delivery code and tests**, added as delivery channels (`registry_row: false`) without expanding the 9-row strategy registry.

### Graphic / text platforms (7)

| Platform | `platform_id` | Registry status | Line / format | Delivery channel | Key specs / notes |
| --- | --- | --- | --- | --- | --- |
| WeChat Official Account | `wechat_article` | `PLANNED` (`DRAFT_ONLY`) | `GZH_EDITORIAL` / HTML | `gzh_deliver.py` → `wechatpy:draft` | Title 64 / 25, `2.35:1` cover |
| Zhihu | `zhihu` | `PLANNED` (`DRAFT_ONLY`) | `ARTICLE_EDITORIAL` / MD | `zhihu_deliver.py` → `wechatsync:zhihu` | Title 100 / 60, `16:9` cover |
| CSDN | `csdn` | `PLANNED` (`DRAFT_ONLY`) | `ARTICLE_EDITORIAL` / MD | `csdn_deliver.py` → `wechatsync:csdn` | Title 100 / 60, `16:9` cover |
| X | `x` | `INTEGRATED` (`MANUAL_ONLY`) | `X_EDITORIAL` / Text | `x_deliver.py` manual package | **280 weighted chars**; optional `1600×900` + ALT |
| Juejin | `juejin` | Delivery-only (unregistered, `DRAFT_ONLY`) | `ARTICLE_EDITORIAL` / MD | `juejin_deliver.py` → `playwright:juejin` | Title 100 / 50, `16:9` cover; category and tags required |
| Toutiao | `toutiao` | Delivery-only (unregistered, `DRAFT_ONLY`) | `ARTICLE_EDITORIAL` / HTML | `toutiao_deliver.py` → `wechatsync:toutiao` | Title 30 / 24, `16:9` cover |
| Weibo | `weibo` | Delivery-only (unregistered, `DRAFT_ONLY`) | `GRAPHIC_TEXT` / HTML | `weibo_deliver.py` → `wechatsync:weibo` | Headline article: title hard 32, `16:9` cover |

> `xiaohongshu_image` sits under `excluded` in `graphic-platforms.yaml` on `main` (Xiaohongshu belongs to the VIDEO line; see [integration status](docs/PLATFORM-INTEGRATION-STATUS.md)).

### Video platforms (6)

| Platform | `platform_id` | Registry status | Aspect / max duration / size | Title (hard/soft) | Cover / uploader |
| --- | --- | --- | --- | --- | --- |
| Douyin | `douyin` | `PLANNED` | 9:16 / ≤900s / ≤4GB | 55 / 30 | `3:4` req · `sau (douyin)` · needs `douyin_policy_ack` |
| WeChat Channels | `shipinhao` | `PLANNED` | 9:16 / ≤1800s / ≤2GB | 22 / 16 | `3:4` req · `sau (tencent)` · **only `--draft` target** |
| Xiaohongshu (video) | `xiaohongshu_video` | `PLANNED` | 9:16 / ≤300s / ≤1GB | 20 / 20 | `3:4` · `sau (xiaohongshu)` · rights open (#51) |
| Bilibili | `bilibili` | `PLANNED` | 9:16 / ≤3600s / ≤8GB | 80 / 60 | `16:9` · `sau (bilibili)` · `--tid` required; public counters |
| Kuaishou | `kuaishou` | Delivery-only (unregistered) | 9:16 / ≤600s / ≤2GB | 30 / 24 | `3:4` · `sau (kuaishou)` |
| YouTube | `youtube` | `PLANNED` | 9:16 / ≤180s / ≤12GB | 100 / 70 | `16:9` · `sau (youtube)` · Shorts vertical window |

## Layer entry points

| Layer | Responsibility | Repository entry points |
| --- | --- | --- |
| Topic and evidence | Bind the account, content intent, sources, and research approval | [Routing](src/contentops/routing/) · [Content contracts](src/contentops/content_kernel/) |
| Production | Produce reviewable article, video, and X editorial outputs | [make_content.py](scripts/make_content.py) · [Easel runtime](docs/UPSTREAM-EASEL.md) |
| Review and handoff | Apply production gates, package for the platform, and check account permissions | [Production gates](scripts/production_gates.py) · [video_deliver.py](scripts/video_deliver.py) · [platform_delivery.py](scripts/platform_delivery.py) |
| Operations | Record actual publication and review metrics by account and reporting window | [Operations loop](docs/PLATFORM-LOCAL-LEARNING-LOOP.md) · [Metrics review](docs/METRICS-REVIEW.md) |

## Quick start

Run these commands with Python from the repository root. They check the local registries, delivery configuration, and development gates.

```bash
python scripts/platforms.py check
python scripts/gzh_deliver.py --help
python scripts/x_deliver.py --help
python scripts/zhihu_deliver.py --help
python scripts/juejin_deliver.py --help
python scripts/toutiao_deliver.py --help
python scripts/csdn_deliver.py --help
python scripts/weibo_deliver.py --help
python scripts/x_longform.py --help
python scripts/dev_check.py
```

Run `python scripts/platform_delivery.py status` to see the seven graphic routes and their registry evidence. `list`, `health` and `self-test` provide offline diagnostics. The legacy `graphic_deliver.py` and `platform_delivery.py dispatch` commands refuse delivery.

See the [runbook](docs/RUNBOOK.md) for production and delivery with real material. The [current state](docs/CURRENT-STATE.md) and linked receipts describe verified capabilities.

## Platform rollout and Orca Bot roadmap

Roll out in order — **Architecture → Spec → Per-platform Dev → Real Verification & Tuning → Orca Bots** — verifying one platform at a time before expanding automation:

1. **One graphic entry per platform**: each platform uses its `scripts/*_deliver.py`. `graphic_deliver.py`, `gzh_workflow_run.py`, and `platform_delivery.py dispatch` cannot write drafts.
2. **Graphic Orca Bots**: allow-lists name only those seven entries and stop at draft readback or a manual package.
3. **M4 · Video line (primary next development focus)**: pick one eligible target (WeChat Channels `--draft` or Bilibili recommended) and run a real film through QC and handoff, then expand to Douyin / Xiaohongshu video / Kuaishou / YouTube.
4. **M5 · Operations loop**: add a pausable review queue, publication receipts, and authorized metrics feeding the next topic cycle.
5. **M6-Video · Video Orca Bots**: once a video platform passes real verification and tuning, enable its dedicated Orca Bot (gated entries only, stopping at human review, writing receipts).

- [Platform rollout & Orca Bot Spec (Chinese)](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md) — dual-line contracts, M1–M6 acceptance criteria, Orca Bot responsibilities, and GitHub governance.
- [Architecture](docs/ARCHITECTURE.md) · [Platform integration status](docs/PLATFORM-INTEGRATION-STATUS.md) · [Documentation index](docs/INDEX.md).
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [License](LICENSE).
